"""出图：单圈单通道 9 张 + 三圈三行叠加 1 张，输出 SVG 字符串。

只用 ``rect / line / polyline / text / circle`` 子集，方便 :mod:`accre.raster`
用 Pillow 光栅化（不引 matplotlib / 浏览器）。

**名次色固定**（不随外观主题变化）：第 1 紫、第 2 绿、第 3 黄。
UI 内联时背景透明（露出磨砂卡）；导出时填深色底。
"""
from __future__ import annotations

from dataclasses import dataclass
from xml.sax.saxutils import escape

import numpy as np

from .ld_reader import acc_time
from .version import APP_NAME, AUTHOR, VERSION

RANK_COLORS = {1: "#A78BFA", 2: "#34D399", 3: "#FACC15"}
RANK_MARKS = {1: "①", 2: "②", 3: "③"}

CHANNELS = {
    "speed": {"title": "速度", "unit": "km/h", "fixed": None},
    "throttle": {"title": "油门", "unit": "%", "fixed": (0.0, 100.0)},
    "brake": {"title": "刹车", "unit": "%", "fixed": (0.0, 100.0)},
}

FONT_FAMILY = "Microsoft YaHei UI, Microsoft YaHei, Segoe UI, sans-serif"


@dataclass(frozen=True)
class ChartStyle:
    bg: str | None = None          # None = 透明（UI 内联）
    text: str = "#F4F6FB"
    muted: str = "#8A93A6"
    grid: str = "rgba(255,255,255,0.08)"
    axis: str = "rgba(255,255,255,0.18)"


@dataclass(frozen=True)
class Preset:
    w: int
    h: int
    font: int
    title: int
    small: int
    line: float
    ml: int
    mr: int
    mt: int
    mb: int
    xticks: int = 7


# 卡片缩略图：保持横向紧凑，线更细（用户反馈：卡片和展开都要减细）
SINGLE_UI = Preset(720, 300, 22, 26, 17, 2.2, 96, 26, 62, 52, 6)
OVERLAY_UI = Preset(1200, 520, 20, 24, 15, 1.9, 126, 28, 108, 46, 7)
# 展开图：更长的横轴 + 更高更细，单独渲染（不把卡片 SVG 拉大）
SINGLE_LARGE = Preset(2850, 520, 26, 30, 19, 1.8, 118, 38, 18, 62, 12)
OVERLAY_LARGE = Preset(5200, 800, 26, 30, 19, 1.8, 160, 48, 104, 66, 14)
SINGLE_EXPORT = Preset(1600, 600, 18, 24, 14, 2.6, 92, 32, 66, 54, 8)
OVERLAY_EXPORT = Preset(3200, 1024, 22, 30, 16, 2.8, 176, 44, 140, 72, 10)

DEFAULT_STYLE = ChartStyle()
EXPORT_STYLE = ChartStyle(bg="#0B0D12")


@dataclass(frozen=True)
class AxisMap:
    """距离轴映射：linear 或按油门/刹车活跃度压缩直道。

    ``x`` 与 ``distance`` 等长，范围 0..N；采样点通过 :meth:`map` 转到 x。
    ``ticks()`` 在 x 上等距取点，再反查实际米数作为标签。
    """
    distance: np.ndarray
    x: np.ndarray
    variable: bool

    @property
    def n(self) -> float:
        return float(self.distance[-1]) if len(self.distance) else 1.0

    def map(self, d):
        return np.interp(d, self.distance, self.x)

    def ticks(self, count: int = 7) -> list[tuple[float, int]]:
        """返回 (变换后位置, 实际距离标签)，位置等视觉间距。"""
        n = self.n
        if not self.variable:
            vals = _x_ticks(int(round(n)), count)
            return [(float(v), int(v)) for v in vals]

        count = max(int(count), 2)
        pos = np.linspace(0.0, n, count)
        dist = np.interp(pos, self.x, self.distance)
        raw: list[tuple[float, int]] = []
        for i, (px, d) in enumerate(zip(pos, dist)):
            if i == 0:
                label = 0
            elif i == count - 1:
                label = int(round(n))
            else:
                label = int(round(float(d) / 10.0) * 10)
            raw.append((float(px), label))

        # 压缩区可能出现取整后重复的标签，保留首个；首尾始终保留。
        out = [raw[0]]
        seen = {raw[0][1]}
        for item in raw[1:-1]:
            if item[1] not in seen:
                out.append(item)
                seen.add(item[1])
        out.append(raw[-1])
        return out

    @classmethod
    def linear(cls, axis: np.ndarray) -> "AxisMap":
        d = np.asarray(axis, dtype=float)
        return cls(d, d.copy(), False)


@dataclass
class PlotLap:
    rank: int
    color: str
    time_str: str
    segment: int
    source_name: str
    speed: np.ndarray
    throttle: np.ndarray
    brake: np.ndarray

    def channel(self, name: str) -> np.ndarray:
        return getattr(self, name)


def _smooth1d(values: np.ndarray, window: int) -> np.ndarray:
    """边缘复制的移动平均；window 会向上取奇数。"""
    w = max(3, int(round(window)))
    if w % 2 == 0:
        w += 1
    if w >= len(values) or len(values) < 2:
        return values.copy()
    pad = w // 2
    padded = np.pad(values, (pad, pad), mode="edge")
    return np.convolve(padded, np.ones(w) / w, mode="valid")[:len(values)]


def make_axis_map(axis: np.ndarray, laps: list[PlotLap],
                  base_weight: float = 0.20,
                  smooth_m: int = 80) -> AxisMap:
    """按踏板活跃度生成可变距离轴。

    全油门 100 + 刹车 0 的区域权重为 ``base_weight``；刹车/松油/滑行/部分油门
    权重接近 1。80 m 平滑会让每个展开区前后各留下约 40 m 的上下文，方便看出弯尾速。
    """
    dist = np.asarray(axis, dtype=float)
    if len(dist) < 2 or not laps:
        return AxisMap.linear(dist)

    m = len(dist)
    acts = []
    for lap in laps:
        thr = np.asarray(lap.throttle, dtype=float).reshape(-1)
        brk = np.asarray(lap.brake, dtype=float).reshape(-1)
        if len(thr) < m:
            thr = np.pad(thr, (0, m - len(thr)), mode="edge")
        if len(brk) < m:
            brk = np.pad(brk, (0, m - len(brk)), mode="edge")
        thr = np.clip(thr[:m], 0.0, 100.0)
        brk = np.clip(brk[:m], 0.0, 100.0)
        acts.append(np.maximum(1.0 - thr / 100.0, brk / 100.0))
    if not acts:
        return AxisMap.linear(dist)

    act = np.nan_to_num(np.max(np.stack(acts), axis=0),
                        nan=1.0, posinf=1.0, neginf=0.0)
    sm = _smooth1d(act, smooth_m)
    base = float(np.clip(base_weight, 0.01, 1.0))
    w = base + (1.0 - base) * np.clip(sm, 0.0, 1.0)
    if not np.all(np.isfinite(w)) or float(np.ptp(w)) < 1e-6:
        return AxisMap.linear(dist)

    cum = np.cumsum(w)
    span = float(cum[-1] - cum[0])
    if span <= 1e-9:
        return AxisMap.linear(dist)
    n = float(dist[-1])
    x = (cum - cum[0]) / span * n
    x[0] = 0.0
    x[-1] = n
    return AxisMap(dist, x, True)


def _esc(s: object) -> str:
    return escape(str(s))


def _num(v: float) -> str:
    return f"{v:.1f}" if abs(v) < 1000 else f"{v:.0f}"


def decimate(x: np.ndarray, y: np.ndarray, ncols: int):
    """每像素列取 min/max 包络，峰值不丢。"""
    if len(x) <= ncols * 2:
        return x, y
    edges = np.linspace(0, len(x), ncols + 1).astype(int)
    xs, ys = [], []
    for a, b in zip(edges[:-1], edges[1:]):
        if b <= a:
            continue
        seg = y[a:b]
        if not np.any(np.isfinite(seg)):
            continue
        i_min = a + int(np.nanargmin(seg))
        i_max = a + int(np.nanargmax(seg))
        for i in (i_min, i_max):
            xs.append(float(x[i]))
            ys.append(float(y[i]))
    return np.asarray(xs), np.asarray(ys)


def _nice_max(vmax: float) -> float:
    if vmax <= 0:
        return 40.0
    return float(np.ceil(vmax / 20.0) * 20.0)


def _x_ticks(n_m: int, target: int = 7) -> list[int]:
    step = 500
    for cand in (100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000):
        step = cand
        if n_m / step <= target:
            break
    ticks = list(range(0, n_m + 1, step))
    if ticks[-1] != n_m and n_m - ticks[-1] < step * 0.6:
        ticks[-1] = n_m
    elif ticks[-1] != n_m:
        ticks.append(n_m)
    return ticks


def _truncate(s: str, max_chars: int) -> str:
    if len(s) <= max_chars:
        return s
    if max_chars <= 4:
        return s[-max_chars:]
    return s[:2] + "…" + s[-(max_chars - 3):]


def _polyline(xs, ys, color: str, lw: float, rank: int) -> str:
    pts = " ".join(f"{a:.1f},{b:.1f}" for a, b in zip(xs, ys))
    return (f'<polyline class="trace rank-{rank}" points="{pts}" fill="none" '
            f'stroke="{color}" stroke-width="{lw}" stroke-linejoin="round" '
            f'stroke-linecap="round"/>')


def _text(x: float, y: float, s: str, size: float, fill: str,
          anchor: str = "start", weight: str = "normal", cls: str = "") -> str:
    c = f' class="{cls}"' if cls else ""
    return (f'<text{c} x="{x:.1f}" y="{y:.1f}" font-size="{size:.1f}" fill="{fill}" '
            f'font-family="{FONT_FAMILY}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{_esc(s)}</text>')


def _y_label(v: float, unit: str) -> str:
    if unit == "km/h":
        return f"{v:.0f}"
    return f"{v:.0f}"


def _bg(p: Preset, st: ChartStyle) -> str:
    if not st.bg:
        return ""
    return f'<rect x="0" y="0" width="{p.w}" height="{p.h}" fill="{st.bg}"/>'


def _plot_area(p: Preset) -> tuple[float, float, float, float]:
    return p.ml, p.mt, p.w - p.mr, p.h - p.mb


def single_svg(axis: np.ndarray, lap: PlotLap, channel: str,
               preset: Preset = SINGLE_UI,
               style: ChartStyle = DEFAULT_STYLE,
               show_header: bool = True,
               amap: AxisMap | None = None) -> str:
    cfg = CHANNELS[channel]
    amap = amap or make_axis_map(axis, [lap])
    y = lap.channel(channel)
    if channel == "speed":
        y = np.maximum(y, 0.0) * 3.6
        vmax = _nice_max(float(np.nanmax(y)) if len(y) else 0)
        vmin = 0.0
    else:
        vmin, vmax = cfg["fixed"]
    l, t, r, b = _plot_area(preset)
    if not show_header:
        t = 16
    pw, ph = r - l, b - t

    def sx(v):
        n = max(amap.n, 1.0)
        return l + (amap.map(np.asarray(v, dtype=float)) / n) * pw

    def sy(v):
        return t + (vmax - np.asarray(v, dtype=float)) / (vmax - vmin) * ph

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{preset.w}" '
           f'height="{preset.h}" viewBox="0 0 {preset.w} {preset.h}" '
           f'preserveAspectRatio="xMidYMid meet">',
           f'<title>{_esc(APP_NAME)} · 第{lap.rank}快 · {cfg["title"]}</title>',
           _bg(preset, style)]

    if show_header:
        # 标题 / 副标题（UI 卡片头已有同样信息时由调用方关掉）
        out.append(_text(22, 30, f'第 {lap.rank} 快 · {cfg["title"]}', preset.title,
                         style.text, weight="bold", cls="chart-title"))
        sub = f'{lap.time_str} · 分段 {lap.segment} · {cfg["unit"]}'
        out.append(_text(preset.w - 22, 30, sub, preset.small, style.muted,
                         anchor="end", cls="chart-sub"))

    # 横向网格 + Y 标签
    for k in range(5):
        v = vmin + (vmax - vmin) * k / 4
        yy = float(sy(v))
        out.append(f'<line class="grid" x1="{l}" y1="{yy:.1f}" x2="{r}" '
                   f'y2="{yy:.1f}" stroke="{style.grid}" stroke-width="1"/>')
        out.append(_text(l - 8, yy + preset.font * 0.36, _y_label(v, cfg["unit"]),
                         preset.font, style.muted, anchor="end", cls="axis-label"))

    # X 刻度（竖网格 + 实际米数标签；可变轴下位置非等距）
    n = max(amap.n, 1.0)
    for pos, v in amap.ticks(preset.xticks):
        xx = l + (pos / n) * pw
        out.append(f'<line class="grid" x1="{xx:.1f}" y1="{t}" x2="{xx:.1f}" '
                   f'y2="{b}" stroke="{style.grid}" stroke-width="1"/>')
        if xx < r - 1:          # 最后一个刻度让位给右下角的轴名
            out.append(_text(xx, b + preset.font + 6, f"{v}", preset.font,
                             style.muted, anchor="middle", cls="axis-label"))

    out.append(_text(r, b + preset.font + 6, "m", preset.small,
                     style.muted, anchor="end", cls="axis-label"))
    # 轴线
    out.append(f'<line x1="{l}" y1="{b}" x2="{r}" y2="{b}" '
               f'stroke="{style.axis}" stroke-width="1"/>')
    out.append(f'<line x1="{l}" y1="{t}" x2="{l}" y2="{b}" '
               f'stroke="{style.axis}" stroke-width="1"/>')

    dx, dy = decimate(axis, y, int(pw))
    out.append(_polyline(sx(dx), sy(dy), lap.color, preset.line, lap.rank))

    if show_header:
        out.append(_text(r, preset.h - 8,
                         f"{APP_NAME} v{VERSION} · {AUTHOR}", preset.small,
                         style.muted, anchor="end", cls="footer"))
    out.append("</svg>")
    return "".join(out)


def overlay_svg(axis: np.ndarray, laps: list[PlotLap],
                preset: Preset = OVERLAY_UI,
                style: ChartStyle = DEFAULT_STYLE,
                show_header: bool = True,
                amap: AxisMap | None = None) -> str:
    """三行叠加图。show_header=False 用于 modal 大图（标题在 modal 头）。"""
    amap = amap or make_axis_map(axis, laps)
    l, t0, r, b = _plot_area(preset)
    t = t0 if show_header else max(84, t0 - 20)
    pw = r - l
    n = max(amap.n, 1.0)
    speed_max = _nice_max(max((float(np.nanmax(x.speed)) * 3.6 for x in laps), default=0))
    legend_y = 58 if show_header else 30

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{preset.w}" '
           f'height="{preset.h}" viewBox="0 0 {preset.w} {preset.h}" '
           f'preserveAspectRatio="xMidYMid meet">',
           f'<title>{_esc(APP_NAME)} · 三圈叠加</title>',
           _bg(preset, style)]
    if show_header:
        out.append(_text(24, 32, "三圈叠加 · 速度 / 油门 / 刹车", preset.title,
                         style.text, weight="bold", cls="chart-title"))
        out.append(_text(preset.w - 24, 32, f"按 1 m 对齐 · 截到最短圈 {n} m",
                         preset.small, style.muted, anchor="end", cls="chart-sub"))

    # 图例：三列；来源相同就只在最左边写一次，避免三行重复长文件名
    same_source = len({lap.source_name for lap in laps}) == 1
    col_w = (preset.w - 48) / max(len(laps), 1)
    max_chars = max(14, int(col_w / (preset.font * 0.62)))
    for i, lap in enumerate(laps):
        cx = 24 + i * col_w
        cy = legend_y
        out.append(f'<rect x="{cx:.1f}" y="{cy - 11}" width="12" height="12" rx="3" '
                   f'fill="{lap.color}"/>')
        out.append(_text(cx + 18, cy, f'{RANK_MARKS.get(lap.rank, "")} {lap.time_str}',
                         preset.font, style.text, weight="bold", cls="legend"))
        sub = f"分段 {lap.segment}"
        if not same_source:
            sub += f' · {_truncate(lap.source_name, max_chars)}'
        out.append(_text(cx + 18, cy + preset.small + 8, sub, preset.small,
                         style.muted, cls="legend-sub"))
    if same_source and laps:
        src = _truncate(laps[0].source_name,
                        max(24, int((preset.w - 48) / (preset.small * 0.62))))
        out.append(_text(24, t - 6, f"来源：{src}", preset.small,
                         style.muted, cls="legend-source"))

    # 行之间留 gap：否则上一行的 0 与下一行的 100 会叠在一起
    gap = preset.small + 6
    row_h = (b - t - 2 * gap) / 3.0
    rows = [
        ("速度", "km/h", "speed", 0.0, speed_max, 3.6, False),
        ("油门", "%", "throttle", 0.0, 100.0, 1.0, True),
        ("刹车", "%", "brake", 0.0, 100.0, 1.0, True),
    ]
    for ri, (title, unit, key, vmin, vmax, scale, zero) in enumerate(rows):
        rt = t + ri * (row_h + gap)
        rb = rt + row_h
        # 左栏固定两列：x=20 行名/单位；l-10 右对齐刻度数字。
        # 三行都画数字 —— 原来只有刹车行有，且和行名挤在同一 x。
        out.append(_text(20, rt + row_h / 2 - 2, title, preset.font + 2,
                         style.text, weight="bold", cls="row-label"))
        out.append(_text(20, rt + row_h / 2 + preset.small + 4, unit,
                         preset.small, style.muted, cls="row-unit"))
        for k in range(5):
            v = vmin + (vmax - vmin) * k / 4
            yy = rb - (v - vmin) / (vmax - vmin) * (row_h - 8) - 4
            out.append(f'<line class="grid" x1="{l}" y1="{yy:.1f}" x2="{r}" '
                       f'y2="{yy:.1f}" stroke="{style.grid}" stroke-width="1"/>')
            out.append(_text(l - 10, yy + preset.small * 0.36,
                             _y_label(v, unit), preset.small, style.muted,
                             anchor="end", cls="axis-label y-axis-label"))
        if zero:
            out.append(f'<line x1="{l}" y1="{rb - 4:.1f}" x2="{r}" y2="{rb - 4:.1f}" '
                       f'stroke="{style.axis}" stroke-width="1"/>')
        out.append(f'<line x1="{l}" y1="{rt + 2:.1f}" x2="{l}" y2="{rb - 4:.1f}" '
                   f'stroke="{style.axis}" stroke-width="1"/>')
        # 轨迹：慢的先画、最快的压在最上面（避免黄线盖住紫线）
        for lap in sorted(laps, key=lambda z: z.rank, reverse=True):
            ys = lap.channel(key)
            if key == "speed":
                ys = np.maximum(ys, 0.0) * 3.6
            dx, dy = decimate(axis, ys, int(pw))
            px = l + (amap.map(dx) / n) * pw
            py = rb - (dy - vmin) / (vmax - vmin) * (row_h - 8) - 4
            out.append(_polyline(px, py, lap.color, preset.line, lap.rank))
        # 底轴
        out.append(f'<line x1="{l}" y1="{rb - 4:.1f}" x2="{r}" y2="{rb - 4:.1f}" '
                   f'stroke="{style.axis}" stroke-width="1"/>')

    # 共享 X 轴标签（只画底部；可变轴下位置非等距，标签为实际米数）
    bottom = t + 3 * row_h + 2 * gap - 4
    for pos, v in amap.ticks(preset.xticks):
        xx = l + (pos / n) * pw
        if xx < r - 1:
            out.append(_text(xx, bottom + preset.font + 8, f"{v}", preset.font,
                             style.muted, anchor="middle", cls="axis-label"))
    out.append(_text(r, bottom + preset.font + 8, "m", preset.small,
                     style.muted, anchor="end", cls="axis-label"))
    if show_header:
        out.append(_text(r, preset.h - 10,
                         f"{APP_NAME} v{VERSION} · {AUTHOR}", preset.small,
                         style.muted, anchor="end", cls="footer"))
    out.append("</svg>")
    return "".join(out)


def lap_from_dict(axis: np.ndarray, d: dict) -> PlotLap:
    return PlotLap(
        rank=int(d["rank"]),
        color=RANK_COLORS.get(int(d["rank"]), "#8A93A6"),
        time_str=acc_time(float(d["dur_raw"])),
        segment=int(d["segment"]),
        source_name=str(d["source_name"]),
        speed=np.asarray(d["speed"], dtype=float),
        throttle=np.asarray(d["throttle"], dtype=float),
        brake=np.asarray(d["brake"], dtype=float),
    )
