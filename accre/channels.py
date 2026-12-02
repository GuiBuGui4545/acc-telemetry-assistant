"""通道模型与统一重采样（200 Hz 时间网格）。

`.ld` 的通道采样率不同（20/50/60/100/200 Hz），切圈/距离/出图都要求对齐到
同一条时间轴，所以这里一次性把需要的通道插值到 ``rate``（默认 200 Hz）。

* 必需通道：TIME / SPEED / THROTTLE / BRAKE；缺一个就跳过该文件并给出原因。
* 只用 ``Channel.count / rate``，未解包的通道也能算时长。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .ld_reader import LdFile

REQUIRED = ("TIME", "SPEED", "THROTTLE", "BRAKE")
DEFAULT_RATE = 200


class MissingChannels(ValueError):
    def __init__(self, missing: list[str]):
        self.missing = list(missing)
        super().__init__("缺少通道：" + ", ".join(self.missing))


@dataclass
class Uniform:
    """一条统一时间轴 + 若干通道数组（全部等长）。"""

    rate: int
    t: np.ndarray
    cols: dict[str, np.ndarray] = field(default_factory=dict)
    duration: float = 0.0

    def __getitem__(self, name: str) -> np.ndarray:
        return self.cols[name]

    def get(self, name: str) -> np.ndarray | None:
        return self.cols.get(name)

    def window(self, a: float, b: float) -> tuple[np.ndarray, dict[str, np.ndarray]]:
        """取 ``[a, b)`` 的行；返回 (相对时间, 各通道切片)。"""
        m = (self.t >= a) & (self.t < b)
        return self.t[m], {k: v[m] for k, v in self.cols.items()}


def required_missing(ld: LdFile) -> list[str]:
    return [n for n in REQUIRED if not ld.has(n)]


def resample(ld: LdFile, rate: int = DEFAULT_RATE,
             names: tuple[str, ...] = REQUIRED) -> Uniform:
    """把通道插值到 ``rate`` Hz 的统一时间轴。

    缺通道时只解包已有的；调用方应先查 :func:`required_missing`。
    """
    if ld.duration <= 0:
        raise ValueError("会话时长为 0，无法重采样")
    n = int(round(ld.duration * rate))
    if n < 10:
        raise ValueError(f"会话过短（{ld.duration:.3f}s）")
    t = np.arange(n, dtype=float) / rate
    cols: dict[str, np.ndarray] = {}
    for name in names:
        c = ld.channels.get(name)
        if not c or not c.values or not c.rate:
            continue
        src_t = np.arange(c.count, dtype=float) / c.rate
        cols[name] = np.interp(t, src_t, np.asarray(c.values, dtype=float))
    return Uniform(rate=rate, t=t, cols=cols, duration=ld.duration)


def resample_for(ld: LdFile, names: tuple[str, ...], rate: int = DEFAULT_RATE) -> Uniform:
    missing = [n for n in names if not ld.has(n)]
    if missing:
        raise MissingChannels(missing)
    return resample(ld, rate=rate, names=names)
