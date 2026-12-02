"""会话扫描：识别结果、车手、重复标记、精简名。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from accre.cli import list_sessions
from accre.library import Library


class TestListSessions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.motec = self.home / "MoTeC"
        self.motec.mkdir()
        self.patch = patch("accre.paths.appdata_dir", return_value=self.home)
        self.patch.start()
        self.lib = Library.load()

        self.a = self._fake("misano-ferrari_296_gt3-1-2026.10.26-21.00.00.ld", b"same")
        self.b = self._fake("misano-ferrari_296_gt3-1-2026.10.26-21.00.01.ld", b"same")
        self.c = self._fake("Imola-ferrari_296_gt3-2-2026.10.20-10.00.00.ld", b"other")

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def _fake(self, name: str, content: bytes) -> Path:
        p = self.motec / name
        p.write_bytes(content)
        return p

    def test_rows_have_new_fields(self):
        rows = list_sessions(self.motec, self.lib)
        self.assertEqual(len(rows), 3)
        for row in rows:
            for key in ("display_name", "driver", "is_dup", "dup_of",
                        "best_lap_ms", "confidence", "track_source"):
                self.assertIn(key, row)
            self.assertTrue(row["ok"], row)

    def test_show_names_include_car(self):
        rows = list_sessions(self.motec, self.lib)
        a = next(r for r in rows if r["path"].endswith(self.a.name))
        self.assertIn("法拉利 296 GT3", a["display_name"])
        self.assertIn("10-26 21:00", a["display_name"])

    def test_duplicate_marks_one_copy(self):
        rows = list_sessions(self.motec, self.lib)
        dups = [r for r in rows if r["is_dup"]]
        self.assertEqual(len(dups), 1)
        self.assertIn(dups[0]["dup_of"], (self.a.name, self.b.name))

    def test_driver_shows_up(self):
        self.lib.set_driver([self.a], "TestDriver")
        rows = list_sessions(self.motec, self.lib)
        a = next(r for r in rows if r["path"].endswith(self.a.name))
        self.assertEqual(a["driver"], "TestDriver")
        self.assertTrue(a["display_name"].startswith("TestDriver · "))

    def test_override_repairs_unrecognized(self):
        bad = self._fake("totally unknown export.ld", b"x")
        rows = list_sessions(self.motec, self.lib)
        row = next(r for r in rows if r["path"].endswith(bad.name))
        self.assertFalse(row["ok"])
        self.lib.set_override(bad, "monza", "bmw_m4_gt3")
        rows = list_sessions(self.motec, self.lib)
        row = next(r for r in rows if r["path"].endswith(bad.name))
        self.assertTrue(row["ok"])
        self.assertEqual(row["track"], "monza")
        self.assertEqual(row["car"], "bmw_m4_gt3")

    def test_missing_dir(self):
        self.assertEqual(list_sessions(self.home / "nope", self.lib), [])


if __name__ == "__main__":
    unittest.main()
