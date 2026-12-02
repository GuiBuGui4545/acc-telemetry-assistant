"""做免安装便携版 zip。

    python build\\build_portable.py
"""
from __future__ import annotations

import sys
import zipfile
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


def main() -> int:
    src = BP.OUT_DIST
    if not (src / f"{BP.APP}.exe").is_file():
        print(f"  ✗ 找不到 {src / (BP.APP + '.exe')}")
        print(f"     先跑：python {HERE / 'build_pack.py'}")
        return 1

    out = BP.OUT
    out.mkdir(parents=True, exist_ok=True)
    zip_path = out / f"ACCMoTeC助手-{V.VERSION}-便携版.zip"
    readme = src / "先看这里.txt"
    readme.write_text(
        f"{V.APP_NAME} v{V.VERSION}（便携版）\r\n"
        f"署名：{V.AUTHOR}　{ V.COPYRIGHT }\r\n"
        "\r\n"
        f"双击 {BP.APP}.exe 启动。不需要安装，不需要 Python。\r\n"
        "\r\n"
        "· 详细说明看 _internal\\docs\\用户手册.md\r\n"
        f"· 导出图片默认写到「文档\\{V.DATA_DIR_NAME}\\导出\\」\r\n"
        "· 卸载 = 直接删掉这个文件夹（导出与外观在文档/AppData 里，不受影响）\r\n"
        "· 需要 Microsoft Edge WebView2 Runtime（Windows 10/11 通常自带）\r\n",
        encoding="utf-8", newline="")

    n = 0
    total = 0
    print(f"  打包 {src}")
    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED,
                             compresslevel=6) as z:
            for p in sorted(src.rglob("*")):
                if p.is_file():
                    arc = Path(BP.APP) / p.relative_to(src)
                    z.write(p, arc)
                    n += 1
                    total += p.stat().st_size
    finally:
        readme.unlink(missing_ok=True)

    print(f"  ✓ {zip_path.name}")
    print(f"    {n} 个文件，源 {total/1024/1024:.1f} MB → "
          f"压缩后 {zip_path.stat().st_size/1024/1024:.1f} MB")
    print(f"\n  用法：解压到任意位置 → 双击「{BP.APP}.exe」")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
