"""回归样本与基线常量。

样本不复制进仓库（体积/所有权）：用用户 MoTeC 目录，或用
``ACCRE_MOTEC_DIR`` 指定。文件不存在时测试 skip，不伪造基线。
"""
from __future__ import annotations

import os
import unittest
from pathlib import Path

from accre import paths

MOTEC = Path(os.environ.get("ACCRE_MOTEC_DIR", str(paths.default_motec_dir())))

MISA = MOTEC / "misano-ferrari_296_gt3-7-2026.10.25-18.47.32.ld"
MISA_EARLY = MOTEC / "misano-ferrari_296_gt3-7-2026.10.25-18.42.42.ld"
MISA_MID = MOTEC / "misano-ferrari_296_gt3-7-2026.10.25-18.46.02.ld"
MISA_FRAG = MOTEC / "misano-ferrari_296_gt3-1-2026.10.25-18.17.02.ld"
NURB = MOTEC / "nurburgring-ferrari_296_gt3-13-2026.10.22-21.45.22.ld"

MISA_SEGMENTS = 12
MISA_VALID = 7
MISA_TOP3_MS = [96220, 96875, 97150]
MISA_TOP3_STR = ["1:36.220", "1:36.875", "1:37.150"]

NURB_SEGMENTS = 22
NURB_VALID = 18
NURB_TOP3_MS = [117195, 117490, 117535]
NURB_TOP3_STR = ["1:57.195", "1:57.490", "1:57.535"]

FRAG_SEGMENTS = 3
FRAG_VALID = 1
FRAG_TOP_MS = 101987
FRAG_TOP_STR = "1:41.987"


def require(path: Path) -> None:
    if not path.is_file():
        raise unittest.SkipTest(f"样本不存在：{path}")
