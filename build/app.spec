# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec · ACC MoTeC 助手。**必须保持 UTF-8 无 BOM**。

路径全部来自环境变量（由 build_pack.py 设成 ASCII 中转路径）：
    ACCRE_SRC_DIR / ACCRE_ART_DIR / ACCRE_DOC_DIR

旧项目踩过的坑：spec 里写中文路径 / spec 带 BOM → PyInstaller 读坏路径，
报 `script '...' not found`，错误还指不到自己。所以这里一个中文路径字面量都不留。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo,
    VarStruct, VSVersionInfo,
)

SRC = Path(os.environ["ACCRE_SRC_DIR"])
ART = Path(os.environ["ACCRE_ART_DIR"])
DOC = Path(os.environ["ACCRE_DOC_DIR"])
ENTRY = SRC / "run_app.py"
sys.path.insert(0, str(SRC))

import accre.version as V  # noqa: E402

datas: list[tuple[str, str]] = []
binaries: list[tuple[str, str]] = []
hidden: list[str] = []

# pywebview / pythonnet / clr_loader 的运行时文件
for pkg in ("webview", "pythonnet", "clr_loader"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hidden += h
    except Exception as e:  # noqa: BLE001
        print(f"WARN collect_all({pkg}): {e}")

datas += [
    (str(SRC / "ui"), "ui"),
    (str(ART / "icon.ico"), "."),
    (str(ART / "appicon.png"), "."),
]
if (DOC / "用户手册.md").is_file():
    datas.append((str(DOC / "用户手册.md"), "docs"))
for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
    if (DOC / name).is_file():
        datas.append((str(DOC / name), "."))

hidden += [
    "accre", "accre.app", "accre.cli", "accre.analysis", "accre.appearance",
    "accre.ld_reader", "accre.channels", "accre.lap", "accre.distance",
    "accre.track", "accre.plot", "accre.raster", "accre.paths",
]

_num = list(V.version_tuple())

a = Analysis(
    [str(ENTRY)],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "scipy", "pandas", "PyQt5", "PyQt6",
              "PySide2", "PySide6", "gi", "cefpython3", "pytest", "IPython"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

APPVER = VSVersionInfo(
    ffi=FixedFileInfo(filevers=tuple(_num), prodvers=tuple(_num)),
    kids=[
        StringFileInfo([StringTable("080404B0", [
            StringStruct("CompanyName", V.AUTHOR),
            StringStruct("FileDescription", V.DESCRIPTION),
            StringStruct("FileVersion", V.VERSION),
            StringStruct("ProductName", V.APP_NAME),
            StringStruct("ProductVersion", V.VERSION),
            StringStruct("LegalCopyright", V.COPYRIGHT),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0804, 1200])]),
    ],
)

exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name=V.APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ART / "icon.ico") if (ART / "icon.ico").is_file() else None,
    version=APPVER,
)

coll = COLLECT(
    exe, a.binaries, a.datas,
    strip=False, upx=False, upx_exclude=[],
    name=V.APP_NAME,
)
