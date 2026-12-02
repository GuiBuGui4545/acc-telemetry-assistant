"""程序化生成应用图标（Pillow），不依赖外部素材。

设计：深色圆角方块 + 三条遥测线（紫/绿/黄），只保留「一次峰谷 + 两条基准线」
两个特征 —— 旧项目实测：16 px 下细节会糊成一团。
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
SIZES = (16, 24, 32, 48, 64, 128, 256)
PURPLE = (167, 139, 250, 255)
GREEN = (52, 211, 153, 255)
YELLOW = (250, 204, 21, 255)
BG = (14, 17, 23, 255)
BORDER = (52, 58, 70, 255)


def _line(draw, pts, color, width):
    draw.line(pts, fill=color, width=width, joint="curve")
    for p in (pts[0], pts[-1]):
        r = width // 2
        draw.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=color)


def master(size: int = 1024) -> Image.Image:
    s = size / 1024.0
    radius = int(232 * s)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1],
                                           radius=radius, fill=255)

    # 内容层（光晕 + 三条线）单独画，最后按圆角裁掉，避免线跑出圆角
    content = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(content)
    gd.ellipse([int(-120 * s), int(-160 * s), int(620 * s), int(520 * s)],
               fill=(124, 58, 237, 46))
    gd.ellipse([int(420 * s), int(620 * s), int(1160 * s), int(1240 * s)],
               fill=(15, 118, 110, 34))
    from PIL import ImageFilter
    content = content.filter(ImageFilter.GaussianBlur(int(90 * s)))
    d = ImageDraw.Draw(content)

    pt = lambda xy: [(int(x * s), int(y * s)) for x, y in xy]  # noqa: E731
    # 速度：一次爬升 + 一次急坠
    _line(d, pt([(150, 560), (300, 380), (440, 500), (580, 250),
                 (700, 450), (800, 330), (880, 400)]), PURPLE, int(78 * s))
    # 油门：低位一条起伏
    _line(d, pt([(150, 735), (320, 700), (450, 725), (590, 690),
                 (730, 725), (880, 700)]), GREEN, int(46 * s))
    # 刹车：更低一条
    _line(d, pt([(150, 845), (350, 820), (540, 850), (720, 825), (880, 840)]),
          YELLOW, int(46 * s))

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    base = Image.new("RGBA", (size, size), BG)
    img.paste(base, (0, 0), mask)
    img.alpha_composite(Image.composite(content, Image.new("RGBA", (size, size), (0, 0, 0, 0)), mask))
    d2 = ImageDraw.Draw(img)
    d2.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius,
                         outline=BORDER, width=max(4, int(10 * s)))
    return img


def preview(im: Image.Image) -> Image.Image:
    W, H = 980, 300
    canvas = Image.new("RGBA", (W, H), (8, 10, 16, 255))
    x = 28
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 18)
    except Exception:
        font = ImageFont.load_default()
    d = ImageDraw.Draw(canvas)
    for s in SIZES:
        icon = im.resize((s, s), Image.LANCZOS)
        y = 70 + (240 - s) // 2
        canvas.alpha_composite(icon, (x, y))
        d.text((x, 250), f"{s}px", fill=(200, 200, 210, 255), font=font)
        x += s + 34
    return canvas


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    im = master(1024)
    icon256 = im.resize((256, 256), Image.LANCZOS)
    ico = OUT / "icon.ico"
    icon256.save(ico, format="ICO", sizes=[(s, s) for s in SIZES])
    im.resize((256, 256), Image.LANCZOS).save(OUT / "appicon.png")
    preview(im).save(OUT / "icon_preview.png")
    print(f"  {ico}  {ico.stat().st_size/1024:.1f} KB")
    print(f"  {OUT / 'appicon.png'}")
    print(f"  {OUT / 'icon_preview.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
