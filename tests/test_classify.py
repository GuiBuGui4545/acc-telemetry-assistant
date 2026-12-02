"""松散识别：文件名关键词、文件头字段、手动指定优先级。"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from accre.classify import classify_ld, display_name, read_header
from accre.track import parse_ld_name


def _write_fake_ld(path: Path, *, date=b"", time=b"", venue=b"", vehicle=b"") -> None:
    """造一个只有文件头的伪 .ld（识别只读前 64 KB，不需要真通道表）。"""
    data = bytearray(64 * 1024)
    data[0x00:0x08] = b"@\x00\x00\x00\x00\x00\x00H"

    def put(offset: int, value: bytes) -> None:
        data[offset:offset + len(value)] = value

    if date:
        put(0x5E, date)
    if time:
        put(0x7E, time)
    if vehicle:
        put(0xDE, vehicle)
    if venue:
        put(0x15E, venue)
    path.write_bytes(bytes(data))


class TestStrictNameStillWorks(unittest.TestCase):
    def test_parse_ld_name_unchanged(self):
        info = parse_ld_name("misano-ferrari_296_gt3-11-2026.10.26-21.40.23.ld")
        self.assertTrue(info["ok"])
        self.assertEqual(info["track"], "misano")
        self.assertEqual(info["time"], "21:40:23")


class TestClassify(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_header_wins(self):
        p = self.dir / "unknown export.ld"
        _write_fake_ld(p, date=b"26/10/2026", time=b"21:40:23",
                       venue=b"misano", vehicle=b"296 GT3")
        info = classify_ld(p)
        self.assertTrue(info["ok"])
        self.assertEqual(info["track"], "misano")
        self.assertEqual(info["car"], "ferrari_296_gt3")
        self.assertEqual(info["date"], "2026.10.26")
        self.assertEqual(info["time"], "21:40:23")
        self.assertEqual(info["confidence"], "high")
        self.assertEqual(info["track_source"], "header")

    def test_filename_keywords(self):
        p = self.dir / "296 GT3 MIS E Q02 MOTEC.ld"
        _write_fake_ld(p)
        info = classify_ld(p)
        self.assertTrue(info["ok"])
        self.assertEqual(info["track"], "misano")
        self.assertEqual(info["car"], "ferrari_296_gt3")
        self.assertEqual(info["track_source"], "name")

    def test_huracan_evo2_from_filename(self):
        p = self.dir / "HURACAN EVO2 MIS E Q04 MOTEC.ld"
        _write_fake_ld(p)
        info = classify_ld(p)
        self.assertEqual(info["track"], "misano")
        self.assertEqual(info["car"], "lamborghini_huracan_gt3_evo2")

    def test_unknown_file_needs_manual(self):
        p = self.dir / "garbage.ld"
        _write_fake_ld(p)
        info = classify_ld(p)
        self.assertFalse(info["ok"])
        self.assertTrue(info["reason"])
        self.assertEqual(info["confidence"], "none")

    def test_override_beats_keywords(self):
        p = self.dir / "296 GT3 MIS E Q02 MOTEC.ld"
        _write_fake_ld(p)
        info = classify_ld(p, override={"track": "imola", "car": "bmw_m4_gt3"})
        self.assertEqual(info["track"], "imola")
        self.assertEqual(info["car"], "bmw_m4_gt3")
        self.assertEqual(info["track_source"], "manual")
        self.assertTrue(info["manual"])

    def test_mtime_fallback(self):
        p = self.dir / "garbage2.ld"
        _write_fake_ld(p)
        info = classify_ld(p)
        self.assertEqual(info["date_source"], "mtime")
        self.assertEqual(info["time_source"], "mtime")

    def test_read_header_missing_file(self):
        header = read_header(self.dir / "nope.ld")
        self.assertEqual(header["text"], "")
        self.assertEqual(header["date"], "")


class TestDisplayName(unittest.TestCase):
    def test_with_driver(self):
        info = {"car_label": "法拉利 296 GT3", "date": "2026.10.26",
                "time": "21:40:23", "name": "x.ld"}
        self.assertEqual(display_name(info, "TestDriver"),
                         "TestDriver · 法拉利 296 GT3 · 10-26 21:40")

    def test_without_driver(self):
        info = {"car_label": "", "date": "2026.10.26", "time": "21:40:23",
                "name": "296 GT3 MIS E Q02 MOTEC.ld"}
        self.assertTrue(display_name(info).startswith("296 GT3 MIS"))
        self.assertIn("10-26 21:40", display_name(info))


if __name__ == "__main__":
    unittest.main()
