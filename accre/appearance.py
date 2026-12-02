"""外观设置持久化与背景图处理（服务端）。

设计系统在 ``ui/appearance.js``（移植自 dsh-ui-appearance）；这里只做：
* settings.json 的原子读写与结构校验/夹取；
* 背景图：读取 → EXIF 转正 → 长边 ≤2560 → WebP → data URL 返回给前端；
* 文件缺失/损坏的自愈。
"""
from __future__ import annotations

import base64
import json
import os
import shutil
from pathlib import Path

from PIL import Image, ImageOps

from . import paths

ROLES = ("accent", "background", "panel", "input", "text", "border")
DARK_PRESETS = {
    "default": {"accent": "#679efe", "background": "#151517", "panel": "#232324",
                "input": "#2c2c2e", "text": "#fafaf9", "border": "#333338"},
    "midnight": {"accent": "#7c9cff", "background": "#1b1e2c", "panel": "#232737",
                 "input": "#202435", "text": "#e6e9f4", "border": "#343a52"},
    "ocean": {"accent": "#4fc3f7", "background": "#0c2231", "panel": "#12303f",
              "input": "#0f2a38", "text": "#e1f1fa", "border": "#1e455c"},
    "forest": {"accent": "#81c784", "background": "#12241b", "panel": "#183026",
               "input": "#152b21", "text": "#e7f0ea", "border": "#2b4637"},
    "rose": {"accent": "#f48fb1", "background": "#291a21", "panel": "#36232d",
             "input": "#2e1f27", "text": "#f7e9ee", "border": "#4a3340"},
    "monochrome": {"accent": "#b4b4b9", "background": "#17171a", "panel": "#202025",
                   "input": "#1c1c20", "text": "#eeeef0", "border": "#333338"},
}

DEFAULT_APPEARANCE = {
    "version": 1,
    "preset": "default",
    "dark": dict(DARK_PRESETS["default"]),
    "surfaceAlpha": 0.80,
    "sidebarAlpha": 0.70,
    "modalAlpha": 0.90,
    "inputAlpha": 0.72,
    "glassBlur": 16,
    "backgroundOpacity": 0.85,
    "backgroundBlur": 18,
    "scrim": 0.45,
}

BOUNDS = {
    "surfaceAlpha": (0.35, 1.0),
    "sidebarAlpha": (0.35, 1.0),
    "modalAlpha": (0.5, 1.0),
    "inputAlpha": (0.35, 1.0),
    "glassBlur": (0.0, 20.0),
    "backgroundOpacity": (0.0, 1.0),
    "backgroundBlur": (0.0, 30.0),
    "scrim": (0.0, 1.0),
}

MAX_BG_BYTES = 50 * 1024 * 1024
MAX_SIDE = 2560


def _hex(v) -> str | None:
    if not isinstance(v, str):
        return None
    s = v.strip().lower()
    if len(s) == 4 and s[0] == "#" and all(c in "0123456789abcdef" for c in s[1:]):
        return "#" + "".join(c * 2 for c in s[1:])
    if len(s) == 7 and s[0] == "#" and all(c in "0123456789abcdef" for c in s[1:]):
        return s
    return None


def sanitize_appearance(raw: object) -> dict:
    out = json.loads(json.dumps(DEFAULT_APPEARANCE))
    if not isinstance(raw, dict):
        return out
    dark = raw.get("dark")
    if isinstance(dark, dict):
        for role in ROLES:
            h = _hex(dark.get(role))
            if h:
                out["dark"][role] = h
    if isinstance(raw.get("preset"), str) and raw["preset"]:
        out["preset"] = raw["preset"]
    for key, (lo, hi) in BOUNDS.items():
        try:
            v = float(raw.get(key, out[key]))
        except (TypeError, ValueError):
            continue
        out[key] = round(max(lo, min(hi, v)), 3)
    return out


def default_appearance() -> dict:
    return json.loads(json.dumps(DEFAULT_APPEARANCE))


def migrate_legacy_data() -> None:
    """把 v0.1.0 的 settings / 背景图复制到新数据目录（不删除旧文件）。

    只在新文件缺失时复制，**不覆盖**新版本已有设置；旧导出目录不迁移。
    """
    try:
        new = paths.settings_path()
        old = paths.legacy_settings_path()
        if not new.exists() and old.is_file():
            new.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old, new)
    except Exception:
        pass
    try:
        new = paths.background_path()
        old = paths.legacy_background_path()
        if not new.exists() and old.is_file():
            new.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old, new)
    except Exception:
        pass


def load_settings() -> dict:
    migrate_legacy_data()
    sp = paths.settings_path()
    data: dict = {}
    try:
        if sp.is_file():
            data = json.loads(sp.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
    except Exception:
        data = {}
    appearance = sanitize_appearance(data.get("appearance"))
    last_dir = data.get("last_dir")
    if not isinstance(last_dir, str):
        last_dir = ""
    last_track = data.get("last_track")
    if not isinstance(last_track, str):
        last_track = ""
    return {"last_dir": last_dir, "last_track": last_track,
            "appearance": appearance}


def save_settings(settings: dict) -> dict:
    sp = paths.settings_path()
    sp.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "last_dir": settings.get("last_dir", ""),
        "last_track": settings.get("last_track", ""),
        "appearance": sanitize_appearance(settings.get("appearance")),
    }
    tmp = sp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, sp)
    return payload


# ------------------------------------------------------------------ 背景图
def background_file() -> Path:
    return paths.background_path()


def has_background() -> bool:
    migrate_legacy_data()
    return background_file().is_file()


def clear_background() -> None:
    p = background_file()
    try:
        if p.is_file():
            p.unlink()
    except OSError:
        pass


def data_url(path: Path, mime: str = "image/webp") -> str:
    b = path.read_bytes()
    return f"data:{mime};base64," + base64.b64encode(b).decode("ascii")


def current_background_data_url() -> str | None:
    migrate_legacy_data()
    p = background_file()
    if not p.is_file():
        return None
    try:
        return data_url(p)
    except OSError:
        return None


def process_background(src: str | Path) -> dict:
    """读取用户选的图片，缩到长边 ≤2560，存 WebP；返回 data URL 与尺寸。"""
    p = Path(src)
    if not p.is_file():
        raise ValueError("图片不存在")
    if p.stat().st_size > MAX_BG_BYTES:
        raise ValueError("图片超过 50 MB")
    try:
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                im = im.convert("RGBA")
                bg = Image.new("RGBA", im.size, (11, 13, 18, 255))
                im = Image.alpha_composite(bg, im).convert("RGB")
            else:
                im = im.convert("RGB")
            im.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
            out = background_file()
            out.parent.mkdir(parents=True, exist_ok=True)
            im.save(out, "WEBP", quality=82, method=6)
            return {"data_url": data_url(out), "width": im.width, "height": im.height}
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"无法读取图片：{type(e).__name__}") from e
