"""一键出安装包：先打 exe，再调 Inno Setup 编 Setup.exe，最后验证产物。

    python build\\build_installer.py
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import build_pack as BP  # noqa: E402
import accre.version as V  # noqa: E402

ISCC_CANDIDATES = (
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
    Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
    Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
)


def find_iscc() -> Path | None:
    for p in ISCC_CANDIDATES:
        if p.is_file():
            return p
    return None


def _run(cmd, cwd=None):
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None,
                          capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def main() -> int:
    print(f"=== 版本 {V.VERSION} ===")
    iscc = find_iscc()
    if not iscc:
        print("  ✗ 找不到 ISCC.exe（安装 Inno Setup 6 后重试）：")
        for p in ISCC_CANDIDATES:
            print(f"    {p}")
        return 1
    print(f"  ISCC  {iscc}")

    print("\n=== 1/3 打 exe ===")
    p = _run([sys.executable, str(HERE / "build_pack.py")])
    for ln in (p.stdout or "").splitlines():
        if ln.strip():
            print("  " + ln)
    if p.returncode != 0:
        print("  ✗ exe 构建失败")
        print((p.stderr or "")[-1200:])
        return 1

    print("\n=== 2/3 编安装包 ===")
    src = BP.OUT_DIST
    exe = src / f"{BP.APP}.exe"
    icon = HERE.parent / "assets" / "icon.ico"
    if not exe.is_file():
        print(f"  ✗ 找不到 {exe}")
        return 1
    if not icon.is_file():
        print(f"  ✗ 找不到图标 {icon}")
        return 1

    # iss 拷到 ASCII 中转目录，并写成 UTF-8 BOM（Inno 6 对无 BOM 中文脚本不保证）
    BP.BUILD.mkdir(parents=True, exist_ok=True)
    iss_copy = BP.BUILD / "installer.iss"
    text = (HERE / "installer.iss").read_text(encoding="utf-8-sig")
    iss_copy.write_text(text, encoding="utf-8-sig")

    out = BP.OUT / "installer"
    out.mkdir(parents=True, exist_ok=True)
    cmd = [str(iscc), f"/DAPPVER={V.VERSION}", f"/DAPPNAME={V.APP_NAME}",
           f"/DDATADIR={V.DATA_DIR_NAME}", "/DOUTNAME=ACCMoTeC助手",
           f"/DICONPATH={icon}", f"/DSourcePath={src}", f"/O{out}",
           str(iss_copy)]
    r = _run(cmd, cwd=BP.BUILD)
    tail = [ln for ln in (r.stdout or "").splitlines() if ln.strip()][-8:]
    for ln in tail:
        print("  " + ln)
    if r.returncode != 0:
        print("  ✗ ISCC 失败：")
        print((r.stdout or "")[-2000:])
        print((r.stderr or "")[-1000:])
        return r.returncode

    print("\n=== 3/3 验证 ===")
    setups = sorted(out.glob("*.exe"), key=lambda q: q.stat().st_mtime, reverse=True)
    if not setups:
        print("  ✗ 输出目录里没有 exe")
        return 1
    s = setups[0]
    print(f"  ✓ 安装包  {s.name}")
    print(f"    {s.stat().st_size/1024/1024:.1f} MB")
    print(f"    版本号里含 {V.VERSION}：{'是' if V.VERSION in s.name else '**否**'}")
    print(f"\n  装到哪：%LOCALAPPDATA%\\Programs\\{V.APP_NAME}\\（默认不弹 UAC）")
    print("  卸载  ：设置 → 应用，或开始菜单里的卸载项")
    print("  ⚠️ 未签名：首次运行 SmartScreen 会提示「未知发布者」，点「仍要运行」即可。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
