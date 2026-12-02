from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from baselines import MISA, MISA_TOP3_STR, require

from accre.analysis import analyze
from accre.version import VERSION


class TestPayload(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require(MISA)
        cls.res = analyze([MISA])
        cls.payload = cls.res.payload()

    def test_contract(self):
        p = self.payload
        for key in ("ok", "elapsed_ms", "app", "track", "axis", "sources",
                    "laps", "charts", "warnings"):
            self.assertIn(key, p)
        self.assertTrue(p["ok"])
        self.assertEqual(p["track"]["key"], "misano")
        self.assertEqual(p["axis"]["step_m"], 1.0)
        self.assertEqual(p["app"]["version"], VERSION)
        self.assertEqual(VERSION, "0.2.1")
        self.assertEqual(p["app"]["name"], "ACC MoTeC 助手")
        self.assertEqual(len(p["sources"]), 1)
        self.assertEqual(len(p["laps"]), 3)
        self.assertEqual([l["time_str"] for l in p["laps"]], MISA_TOP3_STR)
        self.assertEqual(len(p["charts"]["single"]), 9)
        self.assertIn("svg", p["charts"]["overlay"])

    def test_json_serializable(self):
        s = json.dumps(self.payload, ensure_ascii=False)
        self.assertGreater(len(s), 10000)

    def test_warnings(self):
        codes = {w["code"] for w in self.payload["warnings"]}
        self.assertIn("axis_truncated", codes)
        self.assertIn("multi_lap_segments", codes)

    def test_export(self):
        with tempfile.TemporaryDirectory() as td:
            info = self.res.export(Path(td))
            files = info["files"]
            self.assertEqual(len(files), 21)  # 10 png + 10 svg + note
            names = {Path(f).name for f in files}
            self.assertIn("overlay.png", names)
            self.assertIn("rank1_speed.png", names)
            self.assertIn("_说明.txt", names)
            self.assertTrue((Path(td) / "overlay.png").is_file())


if __name__ == "__main__":
    unittest.main()
