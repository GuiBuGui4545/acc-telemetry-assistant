"""单一来源：应用名 / 版本 / 署名。

**所有地方都引用这里**（窗口标题、exe 版本资源、安装包、导出说明、界面页脚），
不要在别处再写一份字符串 —— 旧项目踩过「改一处漏三处」的坑。
"""
from __future__ import annotations

APP_NAME = "ACC MoTeC 助手"
APP_ID = "ACCMoTeC"
VERSION = "0.2.1"
AUTHOR = "GuiBuGui4545"
COPYRIGHT = "© 2026 GuiBuGui4545"
DESCRIPTION = "ACC MoTeC 助手 · .ld 读入 / 切圈 / 对齐 / 出图"

# 数据目录名（Windows 下不带空格，和安装目录名区分；旧项目同一约定）
DATA_DIR_NAME = "ACCMoTeC助手"


def version_tuple() -> tuple[int, int, int, int]:
    """exe 版本资源要 4 段数字；`0.2.1` -> `(0, 2, 1, 0)`。"""
    nums = [int(x) if x.isdigit() else 0 for x in VERSION.split(".")]
    nums = (nums + [0, 0, 0, 0])[:4]
    return tuple(nums)  # type: ignore[return-value]


def line() -> str:
    return f"{APP_NAME} v{VERSION} · {AUTHOR}"
