"""距离轴：由 SPEED 积分出里程，按 1 m 网格重采样，跨圈截到最短。

* SPEED 单位是 m/s（见 ld_reader.UNITS），积分步长 = 1/采样率。
* 负速度按 0 处理（ABS/换挡瞬间的噪声不应让里程倒退）。
* 三圈对齐取 ``floor(min(各圈里程))``，保证同一横坐标在三条线上是同一位置。
"""
from __future__ import annotations

import math
from typing import Mapping

import numpy as np


def speed_cum(speed: np.ndarray, rate: int) -> np.ndarray:
    """累计里程（米），长度与输入相同，首元素 0。"""
    v = np.maximum(np.asarray(speed, dtype=float), 0.0)
    if len(v) == 0:
        return np.zeros(0, dtype=float)
    return np.concatenate([[0.0], np.cumsum(v[1:] / float(rate))])


def common_length(cums: list[np.ndarray], step_m: float = 1.0) -> int:
    """公共轴长度（整数米）；不足 1 m 报错。"""
    if not cums:
        raise ValueError("没有可对齐的圈")
    shortest = min(float(c[-1]) for c in cums if len(c))
    n = int(math.floor(shortest / step_m))
    if n < 1:
        raise ValueError(f"圈里程过短（{shortest:.2f} m）")
    return n


def to_grid(cum: np.ndarray, channels: Mapping[str, np.ndarray],
            n: int, step_m: float = 1.0) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """把一圈通道按累计里程插值到 ``0..n*step`` 的整数网格。

    里程相等的样本（停车段）会被去重，避免 ``np.interp`` 在非严格递增 x 上取值。
    """
    cum = np.asarray(cum, dtype=float)
    if len(cum) < 2:
        raise ValueError("圈样本过少")
    keep = np.concatenate([[True], np.diff(cum) > 1e-9])
    x = cum[keep]
    grid = np.arange(0, n + 1, dtype=float) * step_m
    out: dict[str, np.ndarray] = {}
    for name, vals in channels.items():
        y = np.asarray(vals, dtype=float)[keep]
        out[name] = np.interp(grid, x, y)
    return grid, out


def lap_length(cum: np.ndarray) -> float:
    return float(cum[-1]) if len(cum) else 0.0
