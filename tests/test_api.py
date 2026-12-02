from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from baselines import MISA, require

from accre.app import Api


class FakeWindow:
    def __init__(self, result):
        self.result = result

    def create_file_dialog(self, *args, **kwargs):
        return self.result


class TestApi(unittest.TestCase):
    def test_export_without_result(self):
        api = Api()
        r = api.export_all()
        self.assertFalse(r["ok"])
        self.assertIn("error", r)

    def test_save_appearance_sanitizes(self):
        with tempfile.TemporaryDirectory() as td:
            with patch("accre.paths.appdata_dir", return_value=Path(td)):
                api = Api()
                r = api.save_appearance({"surfaceAlpha": 9,
                                         "dark": {"accent": "#ABC"}})
                self.assertTrue(r["ok"])
                self.assertEqual(r["appearance"]["surfaceAlpha"], 1.0)
                self.assertEqual(r["appearance"]["dark"]["accent"], "#aabbcc")

    def test_chart_svg_requires_result(self):
        api = Api()
        r = api.chart_svg("rank1_speed")
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["code"], "no_result")

    def test_chart_svg_after_analyze(self):
        require(MISA)
        api = Api()
        p = api.analyze([str(MISA)])
        self.assertTrue(p["ok"])
        r = api.chart_svg("rank1_speed")
        self.assertTrue(r["ok"], r)
        self.assertIn('width="2850"', r["svg"])
        r = api.chart_svg("overlay")
        self.assertTrue(r["ok"], r)
        self.assertIn('width="5200"', r["svg"])
        r = api.chart_svg("bad_id")
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["code"], "bad_chart")

    def test_save_last_track(self):
        with tempfile.TemporaryDirectory() as td:
            with patch("accre.paths.appdata_dir", return_value=Path(td)):
                api = Api()
                r = api.save_last_track("misano")
                self.assertTrue(r["ok"])
                data = json.loads((Path(td) / "settings.json").read_text(
                    encoding="utf-8"))
                self.assertEqual(data["last_track"], "misano")

    def test_choose_folder_cancel(self):
        api = Api()
        api._window = FakeWindow(None)
        r = api.choose_folder()
        self.assertFalse(r["ok"])
        self.assertTrue(r["canceled"])

    def test_choose_background(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with patch("accre.paths.appdata_dir", return_value=tmp):
                img = tmp / "bg.png"
                Image.new("RGB", (1200, 800), (30, 40, 60)).save(img)
                api = Api()
                api._window = FakeWindow([str(img)])
                r = api.choose_background()
                self.assertTrue(r["ok"], r)
                self.assertTrue(r["data_url"].startswith("data:image/webp;base64,"))
                self.assertEqual(r["width"], 1200)
                self.assertTrue(api.clear_background()["ok"])

    def test_drivers_and_override(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            motec = home / "MoTeC"
            motec.mkdir()
            ld = motec / "misano-ferrari_296_gt3-1-2026.10.26-21.00.00.ld"
            ld.write_bytes(b"x")
            with patch("accre.paths.appdata_dir", return_value=home):
                api = Api()
                r = api.set_driver([str(ld)], "TestDriver")
                self.assertTrue(r["ok"], r)
                self.assertIn("TestDriver", r["drivers"])
                self.assertEqual(r["sessions"][0]["driver"], "TestDriver")

                r = api.classify_override(str(ld), "imola", "bmw_m4_gt3")
                self.assertTrue(r["ok"], r)
                self.assertEqual(r["session"]["track"], "imola")
                self.assertEqual(r["session"]["car"], "bmw_m4_gt3")

                r = api.classify_override(str(ld), "", "")
                self.assertFalse(r["ok"])

                r = api.clear_driver([str(ld)])
                self.assertEqual(r["sessions"][0]["driver"], "")


if __name__ == "__main__":
    unittest.main()
