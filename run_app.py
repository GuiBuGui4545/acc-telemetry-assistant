"""PyInstaller 入口 / 开发态入口。"""
from __future__ import annotations

import sys

from accre.app import main

if __name__ == "__main__":
    raise SystemExit(main())
