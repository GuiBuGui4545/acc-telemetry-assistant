"""把 :mod:`accre.plot` 产出的 SVG 子集用 Pillow 光栅化成 PNG。

只支持我们自己写出的标签：``rect / line / polyline / text / circle``，
外加 ``g transform="translate(x,y)"`` 与 ``rgba()`` 颜色。导出时 2× 超采样
再 LANCZOS 缩小，线更平滑。

不依赖外部 SVG 渲染器（旧项目实测：无 SVG 库、headless Edge 截图不可用）。
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SVG = "{http://www.w3.org/2000/svg}"
XLINK = "{http://www.w3.org/1999/xlink}href"

_FONTS_DIR = Path(r"C:\Windows\Fonts")
_REGULAR = [  # 中文优先，数字回退 Consolas
    _FONTS_DIR / "msyh.ttc",
    _FONTS_DIR / "simhei.ttf",
    _FONTS_DIR / "arial.ttf",
]
_BOLD = [_FONTS_DIR / "msyhbd.ttc", _FONTS_DIR / "simhei.ttf"] + _REGULAR
_MONO = [_FONTS_DIR / "consola.ttf", _FONTS_DIR / "consolab.ttf"] + _REGULAR


def _font(size: int, family: str = "", weight: str = "") -> ImageFont.FreeTypeFont:
    paths = _BOLD if weight == "bold" else (_MONO if "consol" in family.lower() else _REGULAR)
    for p in paths:
        if p.is_file():
            try:
                return ImageFont.truetype(str(p), max(6, int(round(size))))
            except Exception:
                continue
    return ImageFont.load_default()


def _color(s: str | None, default=None):
    """解析 #rgb / #rrggbb / rgb() / rgba() / none。返回 (r,g,b,a) 或 default。"""
    if not s:
        return default
    s = s.strip()
    if s in ("none", "transparent"):
        return None if s == "none" else (0, 0, 0, 0)
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) >= 6:
            try:
                return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)
            except ValueError:
                return default
    m = re.match(r"rgba?\(([^)]+)\)", s)
    if m:
        parts = [p.strip() for p in m.group(1).replace("/", ",").split(",")]
        try:
            r, g, b = (int(float(parts[i])) for i in range(3))
            a = int(round(float(parts[3]) * 255)) if len(parts) > 3 else 255
            return (r, g, b, max(0, min(255, a)))
        except (ValueError, IndexError):
            return default
    return default


def _points(s: str):
    out = []
    for tok in (s or "").replace(",", " ").split():
        try:
            out.append(float(tok))
        except ValueError:
            pass
    return list(zip(out[0::2], out[1::2]))


def _scale_color(c, k: float):
    if c is None:
        return None
    return (c[0], c[1], c[2], max(0, min(255, int(round(c[3] * k)))))


def _render_tree(root, layer: Image.Image, scale: float, ox: float = 0.0,
                 oy: float = 0.0) -> None:
    draw = ImageDraw.Draw(layer)
    for ch in root:
        tag = ch.tag.replace(SVG, "")
        tr = ch.get("transform", "")
        dx = dy = 0.0
        m = re.match(r"translate\(([-\d.]+)[ ,]+([-\d.]+)\)", tr or "")
        if m:
            dx, dy = float(m.group(1)), float(m.group(2))
        X = lambda v: (float(v) + ox + dx) * scale  # noqa: E731
        Y = lambda v: (float(v) + oy + dy) * scale  # noqa: E731
        opacity = float(ch.get("opacity", 1) or 1)
        if tag == "rect":
            x, y = X(ch.get("x", 0)), Y(ch.get("y", 0))
            w, h = float(ch.get("width", 0)) * scale, float(ch.get("height", 0)) * scale
            fill = _scale_color(_color(ch.get("fill")), opacity)
            stroke = _scale_color(_color(ch.get("stroke")), opacity)
            lw = max(1, int(round(float(ch.get("stroke-width", 1)) * scale)))
            if fill or stroke:
                draw.rectangle([x, y, x + w, y + h], fill=fill, outline=stroke,
                               width=lw if stroke else 0)
        elif tag == "line":
            c = _scale_color(_color(ch.get("stroke")), opacity)
            if not c:
                continue
            lw = max(1, int(round(float(ch.get("stroke-width", 1)) * scale)))
            draw.line([X(ch.get("x1", 0)), Y(ch.get("y1", 0)),
                       X(ch.get("x2", 0)), Y(ch.get("y2", 0))], fill=c, width=lw)
        elif tag == "polyline":
            pts = [(X(a), Y(b)) for a, b in _points(ch.get("points", ""))]
            c = _scale_color(_color(ch.get("stroke")), opacity)
            if c and len(pts) > 1:
                lw = max(1, int(round(float(ch.get("stroke-width", 1)) * scale)))
                draw.line(pts, fill=c, width=lw, joint="curve")
        elif tag == "circle":
            cx, cy = X(ch.get("cx", 0)), Y(ch.get("cy", 0))
            r = float(ch.get("r", 0)) * scale
            fill = _scale_color(_color(ch.get("fill")), opacity)
            stroke = _scale_color(_color(ch.get("stroke")), opacity)
            lw = max(1, int(round(float(ch.get("stroke-width", 1)) * scale)))
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill,
                         outline=stroke, width=lw if stroke else 0)
        elif tag == "text":
            txt = ch.text or ""
            if not txt.strip():
                continue
            size = float(ch.get("font-size", 12)) * scale
            family = ch.get("font-family", "")
            weight = ch.get("font-weight", "normal")
            fnt = _font(size, family, weight)
            fill = _scale_color(_color(ch.get("fill")), opacity)
            if not fill:
                continue
            x, y = X(ch.get("x", 0)), Y(ch.get("y", 0))
            anchor = ch.get("text-anchor", "start")
            try:
                bb = draw.textbbox((0, 0), txt, font=fnt)
                tw = bb[2] - bb[0]
            except Exception:
                tw = len(txt) * size * 0.55
            if anchor == "end":
                x -= tw
            elif anchor == "middle":
                x -= tw / 2
            # SVG y 是基线；Pillow 从顶部画
            draw.text((x, y - size * 0.82), txt, font=fnt, fill=fill)
        elif tag == "g":
            _render_tree(ch, layer, scale, ox + dx, oy + dy)


def svg_to_png(svg: str, out_path: Path, bg: str = "#0B0D12",
               supersample: int = 2) -> tuple[int, int]:
    """渲染 SVG 字符串到 PNG；返回最终像素尺寸。"""
    root = ET.fromstring(svg)
    w = int(round(float(root.get("width", 800))))
    h = int(round(float(root.get("height", 600))))
    ss = max(1, int(supersample))
    W, H = w * ss, h * ss
    base = _color(bg, (11, 13, 18, 255)) or (11, 13, 18, 255)
    canvas = Image.new("RGBA", (W, H), (base[0], base[1], base[2], 255))
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _render_tree(root, layer, float(ss))
    canvas = Image.alpha_composite(canvas, layer)
    if ss != 1:
        canvas = canvas.resize((w, h), Image.LANCZOS)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, "PNG", optimize=True)
    return w, h
