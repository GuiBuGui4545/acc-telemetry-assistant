"""切圈、合格圈双闸门、排序取前三。

边界来源：`TIME` 通道是按「记录段」存的，回跳即分段；用样本对齐公式
``T_N = t_last + dt - t_first_next`` 还原真实圈宽（与游戏计时屏逐毫秒一致）。

**本版判据（有意区别于旧项目）**：里程优先。
1. 已知赛道官方圈长时，先取 ``dist/length ∈ [0.97, 1.06]`` 的分段为候选；
2. 再取候选时长中位数，保留 ``[0.8, 1.25]×中位``；
3. 未知赛道 / 圈长明显不符时，退回「时长中位数 + 候选里程中位数」，并给警告。

这样多圈记录段（``dist`` 是一圈多的整数倍）不会污染时长中位数 ——
旧项目「时长优先」在只有 1 个完整圈的快照上会误判。
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field

import numpy as np

from .channels import Uniform
from .distance import speed_cum
from .ld_reader import LdFile, acc_time

DUR_MIN_FRAC = 0.8
DUR_MAX_FRAC = 1.25
DIST_MIN_FRAC = 0.97
DIST_MAX_FRAC = 1.06
FALLBACK_DIST_MIN = 0.98
FALLBACK_DIST_MAX = 1.05


def lap_boundaries(ld: LdFile, min_seg: float = 20.0) -> list[float]:
    """从 TIME 通道回跳切段，返回累计边界（秒），首元素 0。"""
    t = ld.channels.get("TIME")
    if not t or not t.values:
        return []
    tv = t.values
    segs: list[tuple[int, int]] = []
    start = 0
    for i in range(1, len(tv)):
        if tv[i] < tv[i - 1] - 1e-6:
            segs.append((start, i))
            start = i
    segs.append((start, len(tv)))

    dt = 1.0 / (t.rate or 50.0)
    spans = [c.count / c.rate for c in ld.table if c.rate and c.count]
    session_s = statistics.median(spans) if spans else len(tv) / (t.rate or 50.0)
    bounds = [0.0]
    acc = 0.0
    for k, (a, b) in enumerate(segs):
        if b - 1 <= a:
            dur = 0.0
        else:
            t_last = tv[b - 1]
            if k + 1 < len(segs):
                dur = t_last + dt - tv[segs[k + 1][0]]
            else:
                dur = t_last - tv[a] + dt
        if dur < min_seg or acc + dur > session_s + 0.5:
            if acc + dur > session_s + 0.5:
                break
            continue
        acc += dur
        bounds.append(acc)
    return bounds


@dataclass
class Segment:
    index: int
    t0: float
    dur: float
    dist_m: float
    ratio: float | None
    ok: bool = False
    reason: str = ""

    @property
    def dur_ms(self) -> int:
        from .ld_reader import acc_ms
        return acc_ms(self.dur)

    @property
    def dur_str(self) -> str:
        return acc_time(self.dur)


@dataclass
class LapScan:
    bounds: list[float]
    segments: list[Segment]
    valid: list[Segment]
    warnings: list[dict] = field(default_factory=list)
    track_length_m: float | None = None

    @property
    def signature(self) -> tuple:
        b = self.bounds
        return (round(b[1], 1) if len(b) > 1 else 0.0,
                round(b[-1], 1) if b else 0.0,
                max(0, len(b) - 1))


def _warn(code: str, message: str, **detail) -> dict:
    return {"code": code, "message": message, "detail": detail}


def _fallback_gate(segments: list[Segment], med_all: float) -> list[Segment]:
    cand = [s for s in segments if DUR_MIN_FRAC * med_all <= s.dur <= DUR_MAX_FRAC * med_all]
    dists = [s.dist_m for s in cand if s.dist_m > 0]
    if not dists:
        return []
    dmed = float(np.median(dists))
    return [s for s in cand if s.dist_m > 0
            and FALLBACK_DIST_MIN * dmed <= s.dist_m <= FALLBACK_DIST_MAX * dmed]


def find_laps(ld: LdFile, uniform: Uniform,
              track_length_m: float | None = None) -> LapScan:
    """切圈 + 双闸门；返回全部段/合格段/警告（不抛异常）。"""
    bounds = lap_boundaries(ld)
    segments: list[Segment] = []
    speed = uniform.get("SPEED")
    if speed is None or len(bounds) < 2:
        return LapScan(bounds, [], [], [], track_length_m)
    cum = speed_cum(speed, uniform.rate)
    tt = uniform.t
    for i, (a, b) in enumerate(zip(bounds, bounds[1:])):
        m = (tt >= a) & (tt < b)
        if m.any():
            dist = float(cum[m][-1] - cum[m][0])
        else:
            dist = 0.0
        ratio = (dist / track_length_m) if track_length_m else None
        segments.append(Segment(i, float(a), float(b - a), dist, ratio))

    durs = [s.dur for s in segments if s.dur >= 5]
    if not durs:
        return LapScan(bounds, segments, [], [
            _warn("no_laps", "没有有效分段（TIME 通道没有可用的圈边界）")], track_length_m)
    med_all = float(np.median(durs))
    warnings: list[dict] = []

    if track_length_m:
        cand = [s for s in segments
                if s.dist_m > 0 and DIST_MIN_FRAC <= (s.ratio or 0) <= DIST_MAX_FRAC]
        if cand:
            med = float(np.median([s.dur for s in cand]))
            valid = [s for s in cand if DUR_MIN_FRAC * med <= s.dur <= DUR_MAX_FRAC * med]
            multi = [s.index for s in segments if (s.ratio or 0) > DIST_MAX_FRAC]
            partial = [s.index for s in segments if s.dist_m > 0 and (s.ratio or 0) < DIST_MIN_FRAC]
            vset = {id(s) for s in valid}
            slow = [s.index for s in cand if id(s) not in vset]
            if multi:
                warnings.append(_warn(
                    "multi_lap_segments",
                    f"{len(multi)} 个分段里程超过一整圈（多圈记录，可能含快圈）",
                    segments=multi))
            if partial:
                warnings.append(_warn(
                    "partial_segments",
                    f"{len(partial)} 个分段里程不足一整圈（出站/残圈），已跳过",
                    segments=partial))
            if slow:
                warnings.append(_warn(
                    "slow_segments",
                    f"{len(slow)} 个分段时长远超中位数（慢圈/停站），已跳过",
                    segments=slow))
            valid.sort(key=lambda s: s.dur)
            _mark(segments, valid)
            return LapScan(bounds, segments, valid, warnings, track_length_m)
        warnings.append(_warn(
            "track_length_mismatch",
            "没有分段里程接近官方圈长，改用数据中位数校验",
            track_length_m=track_length_m))

    warnings.append(_warn(
        "unknown_track",
        "赛道圈长未收录或与数据不符，按数据中位数校验里程"))
    valid = _fallback_gate(segments, med_all)
    valid.sort(key=lambda s: s.dur)
    _mark(segments, valid)
    return LapScan(bounds, segments, valid, warnings, track_length_m)


def _mark(segments: list[Segment], valid: list[Segment]) -> None:
    vset = {id(s) for s in valid}
    for s in segments:
        if id(s) in vset:
            s.ok, s.reason = True, "ok"
        elif s.dur < 5:
            s.ok, s.reason = False, "short"
        elif s.ratio is not None and s.ratio > DIST_MAX_FRAC:
            s.ok, s.reason = False, "multi_lap"
        elif s.ratio is not None and s.ratio < DIST_MIN_FRAC:
            s.ok, s.reason = False, "partial"
        else:
            s.ok, s.reason = False, "duration"


def segment_rows(scan: LapScan) -> list[dict]:
    """给命令行/界面用的分段表。"""
    out = []
    for s in scan.segments:
        out.append({
            "index": s.index,
            "dur": round(s.dur, 3),
            "dur_str": s.dur_str,
            "dist_m": round(s.dist_m, 1),
            "ratio": round(s.ratio, 4) if s.ratio is not None else None,
            "ok": s.ok,
            "reason": s.reason,
        })
    return out
