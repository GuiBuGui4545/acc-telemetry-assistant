"""ACC（MoTeC i2）`.ld` 二进制读取器 —— 从旧项目 ``工具/ld_read.py`` 移植。

格式（实测，55 通道）
---------------------
文件头
    0x00  u32  magic
通道表
    0x2C50 起，连续 124 字节记录；相对偏移：
        +0   u32  该通道首样本的绝对文件偏移
        +4   u32  **样本数（不是字节数）**
        +8   u32  会话内运行计数（无用）
        +14  u16  **原生采样率 Hz**（20/50/60/100/200）
        +24  char[32] 通道名
    遇到第一个非法名字停止。

坑（旧项目实测，勿改）
----------------------
* ``+4`` 是 float32 样本数，不是字节数；块长度权威，不需要按物理范围猜截断。
* SPEED 单位是 m/s（不是 km/h）；THROTTLE/BRAKE/CLUTCH 是百分比。
* ACC 的计时刻度是 **2.5 ms**，显示时吸附后**截断**，不是四舍五入：
  ``94.6149982`` 的真值是 ``94.615``，直接截断会错 1 ms。

本版唯一有意改动：``load_only`` 可按需只解包指定通道（默认全部），
省内存；``duration`` 改用 ``count/rate``，不依赖 ``len(values)``。
"""
from __future__ import annotations

import statistics
import struct
from dataclasses import dataclass, field
from typing import Sequence

REC = 124
TABLE_BASE = 0x2C50
NAME_OFF = 24
RATE_OFF = 14

# 单位（按 .ld 实际存储；SPEED 是 m/s）
UNITS: dict[str, str] = {
    "TIME": "s", "LAP_BEACON": "-",
    "G_LAT": "g", "G_LON": "g", "ROTY": "rad/s",
    "STEERANGLE": "deg", "SPEED": "m/s",
    "THROTTLE": "%", "BRAKE": "%", "CLUTCH": "%",
    "GEAR": "-", "RPMS": "rpm",
    "TC": "-", "ABS": "-",
    "SUS_TRAVEL_LF": "mm", "SUS_TRAVEL_RF": "mm",
    "SUS_TRAVEL_LR": "mm", "SUS_TRAVEL_RR": "mm",
    "BRAKE_TEMP_LF": "C", "BRAKE_TEMP_RF": "C",
    "BRAKE_TEMP_LR": "C", "BRAKE_TEMP_RR": "C",
    "TYRE_PRESS_LF": "psi", "TYRE_PRESS_RF": "psi",
    "TYRE_PRESS_LR": "psi", "TYRE_PRESS_RR": "psi",
    "TYRE_TAIR_LF": "C", "TYRE_TAIR_RF": "C",
    "TYRE_TAIR_LR": "C", "TYRE_TAIR_RR": "C",
    "WHEEL_SPEED_LF": "m/s", "WHEEL_SPEED_RF": "m/s",
    "WHEEL_SPEED_LR": "m/s", "WHEEL_SPEED_RR": "m/s",
    "BUMPSTOP_FORCE_LF": "N", "BUMPSTOP_FORCE_RF": "N",
    "BUMPSTOP_FORCE_LR": "N", "BUMPSTOP_FORCE_RR": "N",
}
for _w in ("LF", "RF", "LR", "RR"):
    UNITS[f"BUMPSTOPUP_RIDE_{_w}"] = "0/1"
    UNITS[f"BUMPSTOPDN_RIDE_{_w}"] = "0/1"
for _e in ("ET", "TL", "TD", "TB", "TW", "W", "Dy", "AP", "GR"):
    UNITS[f"EN_{_e}"] = "-"

# 只用于报告，不做截断
SANITY: dict[str, tuple[float, float]] = {
    "THROTTLE": (-1, 101), "BRAKE": (-1, 101), "CLUTCH": (-1, 101),
    "SPEED": (-1, 400), "RPMS": (-3000, 20000), "GEAR": (-2, 12),
    "STEERANGLE": (-400, 400), "G_LAT": (-10, 10), "G_LON": (-10, 10),
    "ROTY": (-10, 10), "TC": (0, 30), "ABS": (0, 30),
    "TIME": (0, 1e6), "LAP_BEACON": (-2, 2),
}


@dataclass
class Channel:
    name: str
    ptr: int
    count: int                     # float32 样本数（来自通道表）
    rate: int = 0                  # 原生采样率 Hz
    values: tuple = field(default=(), repr=False)

    @property
    def n(self) -> int:
        return len(self.values)

    @property
    def span(self) -> float:
        """该通道时间轴长度（秒）；用 count/rate，未解包也算得出来。"""
        return self.count / self.rate if self.rate else 0.0

    @property
    def loaded(self) -> bool:
        return bool(self.values)

    def __repr__(self) -> str:
        if not self.values:
            return f"<{self.name} n={self.count} @{self.rate}Hz (未加载)>"
        return (f"<{self.name} n={self.n} @{self.rate}Hz "
                f"{min(self.values):.3f}..{max(self.values):.3f}>")


class LdFile:
    """读取一个 ACC `.ld`。`load_only` 为 None 时解包全部通道。"""

    def __init__(self, path: str, load_only: Sequence[str] | None = None):
        self.path = str(path)
        with open(self.path, "rb") as fh:
            self.raw = fh.read()
        self.table: list[Channel] = []
        self._read_table()
        self.channels: dict[str, Channel] = {c.name: c for c in self.table}
        only = None if load_only is None else {str(n).upper() for n in load_only}
        for c in self.table:
            if only is None or c.name.upper() in only:
                self._load(c)
        self.duration = self._duration()

    def _read_table(self) -> None:
        off = TABLE_BASE
        while off + REC <= len(self.raw):
            raw = self.raw[off + NAME_OFF:off + NAME_OFF + 32]
            name = raw.split(b"\x00")[0].decode("latin-1").strip()
            if not name or not all(ch.isalnum() or ch == "_" for ch in name):
                break
            ptr, count, _counter = struct.unpack_from("<III", self.raw, off)
            rate = struct.unpack_from("<H", self.raw, off + RATE_OFF)[0]
            if count > 0 and 0 < ptr < len(self.raw) and ptr + count * 4 <= len(self.raw):
                self.table.append(Channel(name, ptr, count, rate))
            off += REC
        if not self.table:
            raise ValueError(f"{self.path}: channel table not found")

    def _load(self, ch: Channel) -> None:
        ch.values = struct.unpack_from(f"<{ch.count}f", self.raw, ch.ptr)

    def _duration(self) -> float:
        spans = [c.span for c in self.table if c.rate and c.count]
        return statistics.median(spans) if spans else 0.0

    # ------------------------------------------------------------ helpers
    def rate_of(self, name: str) -> int:
        c = self.channels.get(name)
        return c.rate if c else 0

    def has(self, name: str) -> bool:
        c = self.channels.get(name)
        return bool(c and c.count > 0)

    def sanity(self) -> list[tuple[str, str]]:
        out = []
        for c in self.table:
            if not c.values:
                out.append((c.name, "未加载" if c.count else "无样本"))
                continue
            lo, hi = SANITY.get(c.name, (float("-inf"), float("inf")))
            mn, mx = min(c.values), max(c.values)
            if mn < lo or mx > hi:
                out.append((c.name, f"超范围 {mn:.3f}..{mx:.3f} 期望 {lo}..{hi}"))
        return out


def acc_ms(sec: float) -> int:
    """ACC 方式：吸附 0.5 ms 网格后**截断**（不是四舍五入）。

    ACC 的时钟刻度是 2.5 ms；圈速只会以 .0/.5 ms 结尾。
    顺序不能反：先吸附再截断，否则 float32 噪声会让 94.615 变成 94614。
    """
    ms = float(sec) * 1000.0
    return int(round(ms * 2.0) / 2.0)


def acc_sec(sec: float) -> float:
    """截断到毫秒后的秒数（供 ``f"{acc_sec(x):.3f}"`` 用）。"""
    return acc_ms(sec) / 1000.0


def acc_time(sec: float) -> str:
    """ACC 风格 ``m:ss.mmm``（截断到毫秒）。"""
    m = acc_ms(sec)
    return f"{m // 60000}:{(m % 60000) // 1000:02d}.{m % 1000:03d}"


if __name__ == "__main__":  # pragma: no cover
    import sys

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    from .paths import default_motec_dir

    p = sys.argv[1] if len(sys.argv) > 1 else next(
        iter(sorted(default_motec_dir().glob("*.ld"))), None)
    if not p:
        raise SystemExit("没有 .ld")
    ld = LdFile(str(p))
    print(f"file      : {p}")
    print(f"channels  : {len(ld.table)}")
    print(f"duration  : {ld.duration:.3f} s\n")
    print(f"{'通道':22}{'样本':>9}{'采样率':>9}{'时长(s)':>10}{'最小':>12}{'最大':>12}")
    for c in ld.table:
        if not c.values:
            print(f"{c.name:22}{c.count:>9}{c.rate:>9}{c.span:>10.3f}{'-':>12}{'-':>12}")
            continue
        print(f"{c.name:22}{c.n:>9}{c.rate:>9}{c.span:>10.3f}"
              f"{min(c.values):>12.3f}{max(c.values):>12.3f}")
