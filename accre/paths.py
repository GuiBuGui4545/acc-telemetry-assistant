"""运行路径解析：开发态 / 打包态 / 用户目录，**不写死任何绝对路径**。

- 资源（ui / 图标 / 手册）：冻结后在 ``sys._MEIPASS``，开发态在项目根。
- 用户数据：``%APPDATA%\\ACCMoTeC助手``（settings / 背景 / 日志）。
- 导出：优先「文档\\ACCMoTeC助手\\导出」，不可写时回退 ``%APPDATA%``。
- 旧版 v0.1.0 的数据目录 ``ACC遥测助手`` 通过 ``legacy_*`` 做一次性迁移。
"""
from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path

from .version import DATA_DIR_NAME

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# v0.1.0 的数据目录名（只用于迁移；不要在新代码里写这个路径）
LEGACY_DATA_DIR_NAME = "ACC遥测助手"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_dir() -> Path:
    """ui/ 图标/ 文档所在根目录。"""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return PROJECT_ROOT


def ui_dir() -> Path:
    return resource_dir() / "ui"


def asset(name: str) -> Path:
    return resource_dir() / name


def docs_dir() -> Path:
    return resource_dir() / "docs"


def _known_folder(folder_id: str) -> Path | None:
    """用 Win32 已知文件夹拿「文档」路径（兼容 OneDrive 重定向）。"""
    if os.name != "nt":
        return None
    try:
        from ctypes import POINTER, byref, c_void_p

        class GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", wintypes.DWORD),
                ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8),
            ]

        # FOLDERID_Documents {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
        guid = GUID(
            0xFDD39AD0, 0x238F, 0x46AF,
            (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7),
        )
        ptr = c_void_p()
        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32
        res = shell32.SHGetKnownFolderPath(byref(guid), 0, None, byref(ptr))
        if res != 0 or not ptr.value:
            return None
        try:
            path = ctypes.wstring_at(ptr.value)
        finally:
            ole32.CoTaskMemFree(ptr)
        return Path(path) if path else None
    except Exception:
        return None


def documents_dir() -> Path:
    for cand in (
        _known_folder("Documents"),
        Path.home() / "Documents",
        Path(os.environ.get("USERPROFILE", "")) / "Documents",
    ):
        if cand and cand.is_dir():
            return cand
    return Path.home()


def _roaming_base() -> Path:
    return Path(os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming"))


def _local_base() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local"))


def appdata_dir() -> Path:
    return _roaming_base() / DATA_DIR_NAME


def localappdata_dir() -> Path:
    return _local_base() / DATA_DIR_NAME


def legacy_appdata_dir() -> Path:
    return _roaming_base() / LEGACY_DATA_DIR_NAME


def legacy_localappdata_dir() -> Path:
    return _local_base() / LEGACY_DATA_DIR_NAME


def settings_path() -> Path:
    return appdata_dir() / "settings.json"


def legacy_settings_path() -> Path:
    return legacy_appdata_dir() / "settings.json"


def background_path() -> Path:
    return appdata_dir() / "appearance" / "background.webp"


def legacy_background_path() -> Path:
    return legacy_appdata_dir() / "appearance" / "background.webp"


def log_dir() -> Path:
    return localappdata_dir() / "logs"


def legacy_log_dir() -> Path:
    return legacy_localappdata_dir() / "logs"


def legacy_export_root() -> Path:
    """v0.1.0 的导出目录；只用于文档/迁移说明，不自动搬走用户产物。"""
    return documents_dir() / LEGACY_DATA_DIR_NAME / "导出"


def export_root() -> Path:
    """导出根目录；保证可写。"""
    preferred = documents_dir() / DATA_DIR_NAME / "导出"
    fallback = appdata_dir() / "导出"
    return writable_dir(preferred, fallback)


def writable_dir(preferred: Path, fallback: Path | None = None) -> Path:
    """优先 preferred，写不了就退到 fallback（默认 appdata）。"""
    fallback = fallback or (appdata_dir() / "导出")
    for cand in (preferred, fallback):
        try:
            cand.mkdir(parents=True, exist_ok=True)
            probe = cand / "._writable_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return cand
        except Exception:
            continue
    return fallback


def default_motec_dir() -> Path:
    env = os.environ.get("ACCRE_MOTEC_DIR")
    if env:
        return Path(env)
    return documents_dir() / "Assetto Corsa Competizione" / "MoTeC"


def safe_print(*args, **kwargs) -> None:
    """console=False 冻结时 sys.stdout 可能是 None/无效句柄，禁止裸 print。"""
    stream = sys.stdout
    if stream is None:
        return
    try:
        print(*args, **kwargs)
    except Exception:
        pass


def ensure_dirs() -> None:
    for d in (appdata_dir(), background_path().parent, log_dir()):
        try:
            d.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
