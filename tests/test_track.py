from __future__ import annotations

import unittest

from accre.track import (car_label, lookup_car, lookup_track, parse_ld_name,
                         track_label)


class TestParseName(unittest.TestCase):
    def test_normal(self):
        p = parse_ld_name(
            "red_bull_ring-ferrari_296_gt3-4-2026.10.04-13.52.06.ld")
        self.assertTrue(p["ok"])
        self.assertEqual(p["track"], "red_bull_ring")
        self.assertEqual(p["car"], "ferrari_296_gt3")
        self.assertEqual(p["num"], 4)
        self.assertEqual(p["date"], "2026.10.04")
        self.assertEqual(p["time"], "13:52:06")

    def test_path_stem_trap(self):
        # Path.stem 会把 .58 当扩展名；这里必须保留秒
        p = parse_ld_name(
            r"C:\x\misano-ferrari_296_gt3-7-2026.10.25-18.47.32.ld")
        self.assertTrue(p["ok"])
        self.assertEqual(p["time"], "18:47:32")

    def test_uppercase_track(self):
        p = parse_ld_name("Imola-ferrari_296_gt3-2-2026.10.20-10.00.00.ld")
        self.assertEqual(p["track"], "imola")
        self.assertEqual(track_label(p["track"]), "伊莫拉")

    def test_invalid(self):
        p = parse_ld_name("garbage.txt")
        self.assertFalse(p["ok"])
        self.assertTrue(p["reason"])


class TestLookups(unittest.TestCase):
    def test_unknown_car(self):
        c = lookup_car("some_future_gt3_2027")
        self.assertFalse(c["known"])
        self.assertEqual(c["label"], "some_future_gt3_2027")

    def test_known_car(self):
        self.assertEqual(car_label("ferrari_296_gt3"), "法拉利 296 GT3")

    def test_unknown_track(self):
        t = lookup_track("never_seen_track")
        self.assertFalse(t["known"])
        self.assertIsNone(t["length_m"])


if __name__ == "__main__":
    unittest.main()
