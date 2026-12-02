"""一键打包 exe：ASCII 中转 → PyInstaller onedir → 自检。

用法：
    python build\\build_pack.py            # 构建
    python build\\build_pack.py --check    # 只看现状（不构建）

为什么中转：项目路径含中文，PyInstaller 在中文 + 代码页组合下踩过 BOM、
`script not found`、命令行截断。构建输入/输出全部放到
`%LOCALAPPDATA%\\accre-build\\`（纯 ASCII），构建完再拷回项目 `build/out/`。
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

# 构建脚本可能在 GBK 控制台里跑：UTF-8 重配 + replace，避免 ✗/⚠ 直接崩
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
import accre.version as V  # noqa: E402

BUILD = Path(os.environ.get("ACCRE_BUILD_ROOT")
             or (Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
                 / "accre-build"))
VENV = BUILD / "venv"
VENV_PY = VENV / "Scripts" / "python.exe"
STAGE = BUILD / "stage"
DIST = BUILD / "dist"
WORK = BUILD / "work"
OUT = PROJECT / "build" / "out"
APP = V.APP_NAME
OUT_DIST = OUT / "dist" / APP
REQ_BUILD = PROJECT / "requirements-build.txt"


def _run(cmd, cwd=None, env=None, quiet=False) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env,
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0 and not quiet:
        print("  ✗ 命令失败:", " ".join(str(c) for c in cmd))
        for ln in (p.stdout or "").splitlines()[-20:]:
            print("    " + ln)
        for ln in (p.stderr or "").splitlines()[-10:]:
            print("    " + ln)
    return p


def ensure_venv() -> bool:
    BUILD.mkdir(parents=True, exist_ok=True)
    if not VENV_PY.is_file():
        print("  创建构建 venv（ASCII 路径）…")
        base = getattr(sys, "_base_executable", sys.executable)
        p = _run([str(base), "-m", "venv", str(VENV)])
        if p.returncode != 0:
            return False
    stamp = VENV / "requirements.stamp"
    digest = hashlib.sha256(
        REQ_BUILD.read_bytes() + (PROJECT / "requirements.txt").read_bytes()
    ).hexdigest()[:16]
    if stamp.is_file() and stamp.read_text(encoding="utf-8").strip() == digest:
        print("  构建 venv 已是最新")
        return True
    print("  安装构建依赖（首次可能 1–3 分钟）…")
    p = _run([str(VENV_PY), "-m", "pip", "install", "--disable-pip-version-check",
              "--progress-bar", "off", "-r", str(REQ_BUILD)])
    if p.returncode != 0:
        return False
    stamp.write_text(digest, encoding="utf-8")
    return True


def _ignore(dirname: str, names: list[str]):
    return [n for n in names if n in ("__pycache__", ".pytest_cache")
            or n.endswith((".pyc", ".pyo"))]


def stage() -> bool:
    if STAGE.exists():
        shutil.rmtree(STAGE)
    (STAGE / "src").mkdir(parents=True)
    (STAGE / "art").mkdir(parents=True)
    (STAGE / "docs").mkdir(parents=True)
    shutil.copytree(PROJECT / "accre", STAGE / "src" / "accre", ignore=_ignore)
    shutil.copytree(PROJECT / "ui", STAGE / "src" / "ui", ignore=_ignore)
    shutil.copy2(PROJECT / "run_app.py", STAGE / "src" / "run_app.py")
    for name in ("icon.ico", "appicon.png"):
        src = PROJECT / "assets" / name
        if src.is_file():
            shutil.copy2(src, STAGE / "art" / name)
        else:
            print(f"  ⚠️ 缺图标 {src}（先跑 build/icon_make.py）")
    for src, dest in (
        (PROJECT / "docs" / "用户手册.md", "用户手册.md"),
        (PROJECT / "LICENSE", "LICENSE"),
        (PROJECT / "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.md"),
    ):
        if src.is_file():
            shutil.copy2(src, STAGE / "docs" / dest)
        else:
            print(f"  ⚠️ 缺文档 {src}")
    shutil.copy2(PROJECT / "build" / "app.spec", STAGE / "app.spec")
    # 中转根目录必须 ASCII；stage 内只允许「用户手册.md」这个中文数据文件名
    # （旧项目实测：ASCII 父目录 + 中文 datas 文件名可用，spec 用 UTF-8 读取）。
    try:
        str(STAGE).encode("ascii")
    except UnicodeEncodeError:
        print(f"  [X] 中转目录含非 ASCII：{STAGE}")
        return False
    allowed = {"docs/用户手册.md"}
    for p in STAGE.rglob("*"):
        rel = str(p.relative_to(STAGE)).replace("\\", "/")
        if any(ord(ch) > 127 for ch in rel) and rel not in allowed:
            print(f"  [X] 中转目录出现非 ASCII 路径：{rel}")
            return False
    print(f"  备料完成  {STAGE}")
    return True


def build() -> bool:
    print("  运行 PyInstaller（约 1–2 分钟）…")
    env = dict(os.environ)
    env["ACCRE_SRC_DIR"] = str(STAGE / "src")
    env["ACCRE_ART_DIR"] = str(STAGE / "art")
    env["ACCRE_DOC_DIR"] = str(STAGE / "docs")
    if WORK.exists():
        shutil.rmtree(WORK, ignore_errors=True)
    cmd = [str(VENV_PY), "-m", "PyInstaller", str(STAGE / "app.spec"),
           "--noconfirm", "--clean", "--distpath", str(DIST), "--workpath", str(WORK)]
    p = _run(cmd, cwd=STAGE, env=env, quiet=True)
    (BUILD / "build.log").write_text((p.stdout or "") + "\n" + (p.stderr or ""),
                                     encoding="utf-8", errors="replace")
    if p.returncode != 0:
        print("  ✗ 构建失败，最后 30 行：")
        for ln in ((p.stdout or "") + "\n" + (p.stderr or "")).splitlines()[-30:]:
            print("    " + ln)
        return False
    src = DIST / APP
    if not (src / f"{APP}.exe").is_file():
        print(f"  ✗ 构建产物缺 exe：{src}")
        return False
    if OUT_DIST.parent.exists():
        shutil.rmtree(OUT_DIST.parent, ignore_errors=True)
    OUT_DIST.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, OUT_DIST)
    print(f"  产物  {OUT_DIST}")
    return True


def check(run_selftest: bool = True) -> bool:
    print(f"  {'=' * 52}")
    ok = True
    exe = OUT_DIST / f"{APP}.exe"
    if exe.is_file():
        print(f"  ✓ 主程序  {exe.name}  {exe.stat().st_size/1e6:.1f} MB")
    else:
        print(f"  ✗ 缺主程序 {exe}")
        return False
    internal = OUT_DIST / "_internal"
    for rel in ("ui/index.html", "ui/appearance.js", "icon.ico",
                "docs/用户手册.md"):
        p = internal / rel
        print(f"  {'✓' if p.is_file() else '✗'} _internal/{rel}")
        ok &= p.is_file()
    for rel in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        p = internal / rel
        print(f"  {'·' if p.is_file() else '✗'} _internal/{rel}")
        ok &= p.is_file()
    total = sum(p.stat().st_size for p in OUT_DIST.rglob("*") if p.is_file())
    print(f"  · 整包  {total/1024/1024:.1f} MB")
    if run_selftest and exe.is_file():
        rep = OUT / "selftest.json"
        print("  冻结 exe 自检…")
        p = _run([str(exe), "--self-test", "--report", str(rep)])
        for ln in (p.stdout or "").splitlines()[-4:]:
            print("    " + ln)
        if p.returncode != 0:
            print("  ✗ 冻结 exe 自检失败")
            ok = False
        else:
            print(f"  ✓ 自检报告  {rep}")
    print(f"  {'=' * 52}")
    return ok


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    print("=== 1/3 构建环境 ===")
    if not ensure_venv():
        return 1
    if mode == "--check":
        return 0 if check() else 1
    print("=== 2/3 备料 + 构建 ===")
    if not stage():
        return 1
    if not build():
        return 1
    print("=== 3/3 自检 ===")
    return 0 if check() else 1


if __name__ == "__main__":
    raise SystemExit(main())
