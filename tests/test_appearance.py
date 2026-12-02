from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from accre import appearance as AP


class TestSanitize(unittest.TestCase):
    def test_defaults(self):
        a = AP.sanitize_appearance(None)
        self.assertEqual(a["dark"]["background"], "#151517")
        self.assertEqual(a["surfaceAlpha"], 0.80)

    def test_clamp_and_hex(self):
        a = AP.sanitize_appearance({
            "dark": {"background": "#ABC", "panel": "nope", "text": "#AABBCC"},
            "surfaceAlpha": 9, "glassBlur": -3, "scrim": "x",
        })
        self.assertEqual(a["dark"]["background"], "#aabbcc")
        self.assertEqual(a["dark"]["panel"], "#232324")
        self.assertEqual(a["dark"]["text"], "#aabbcc")
        self.assertEqual(a["surfaceAlpha"], 1.0)
        self.assertEqual(a["glassBlur"], 0.0)
        self.assertEqual(a["scrim"], 0.45)


class TestSettings(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            with patch("accre.paths.appdata_dir", return_value=Path(td)):
                s = {"last_dir": "C:/x", "last_track": "misano",
                     "appearance": {"preset": "ocean", "surfaceAlpha": 0.6}}
                AP.save_settings(s)
                got = AP.load_settings()
                self.assertEqual(got["last_dir"], "C:/x")
                self.assertEqual(got["last_track"], "misano")
                self.assertEqual(got["appearance"]["preset"], "ocean")
                self.assertAlmostEqual(got["appearance"]["surfaceAlpha"], 0.6)

    def test_legacy_migration(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            old = tmp / "old"
            new = tmp / "new"
            (old / "appearance").mkdir(parents=True)
            (old / "settings.json").write_text(json.dumps({
                "last_dir": "D:/MoTeC", "last_track": "monza",
                "appearance": {"preset": "forest"},
            }, ensure_ascii=False), encoding="utf-8")
            (old / "appearance" / "background.webp").write_bytes(b"RIFFxxxx")
            with patch("accre.paths.appdata_dir", return_value=new), \
                    patch("accre.paths.legacy_appdata_dir", return_value=old):
                AP.migrate_legacy_data()
                self.assertTrue((new / "settings.json").is_file())
                self.assertTrue((new / "appearance" / "background.webp").is_file())
                got = AP.load_settings()
                self.assertEqual(got["last_track"], "monza")
                self.assertEqual(got["appearance"]["preset"], "forest")
                # 已有新设置时不被旧设置覆盖
                AP.save_settings({"last_dir": "E:/new", "last_track": "imola",
                                  "appearance": {"preset": "ocean"}})
                AP.migrate_legacy_data()
                got = AP.load_settings()
                self.assertEqual(got["last_track"], "imola")
                self.assertEqual(got["appearance"]["preset"], "ocean")


class TestBackground(unittest.TestCase):
    def test_process_and_clear(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with patch("accre.paths.appdata_dir", return_value=tmp):
                src = tmp / "in.png"
                Image.new("RGB", (3000, 1200), (40, 60, 90)).save(src)
                info = AP.process_background(src)
                self.assertEqual(info["width"], 2560)
                self.assertEqual(info["height"], 1024)
                self.assertTrue(info["data_url"].startswith("data:image/webp;base64,"))
                self.assertTrue(AP.has_background())
                AP.clear_background()
                self.assertFalse(AP.has_background())
                self.assertIsNone(AP.current_background_data_url())

    def test_bad_image(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with patch("accre.paths.appdata_dir", return_value=tmp):
                bad = tmp / "bad.png"
                bad.write_text("not an image", encoding="utf-8")
                with self.assertRaises(ValueError):
                    AP.process_background(bad)


if __name__ == "__main__":
    unittest.main()
