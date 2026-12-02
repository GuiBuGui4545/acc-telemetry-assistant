from __future__ import annotations

import unittest

from baselines import MISA, require

from accre.ld_reader import LdFile, acc_ms, acc_sec, acc_time


class TestAccTime(unittest.TestCase):
    def test_ms_snap_and_truncate(self):
        # 真值在 2.5 ms 网格上；先吸附再截断
        self.assertEqual(acc_ms(94.615), 94615)
        self.assertEqual(acc_ms(94.6149982), 94615)
        self.assertEqual(acc_ms(91.2225), 91222)
        self.assertEqual(acc_time(94.615), "1:34.615")
        self.assertEqual(acc_sec(94.615), 94.615)

    def test_negative_and_zero(self):
        self.assertEqual(acc_ms(0.0), 0)
        self.assertEqual(acc_time(0.0), "0:00.000")


class TestLdFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require(MISA)
        cls.ld = LdFile(str(MISA), load_only=("TIME", "SPEED", "THROTTLE", "BRAKE"))

    def test_channels(self):
        self.assertEqual(len(self.ld.table), 55)
        self.assertTrue(self.ld.has("TIME"))
        self.assertTrue(self.ld.has("SPEED"))
        self.assertEqual(self.ld.rate_of("TIME"), 50)
        self.assertEqual(self.ld.rate_of("SPEED"), 60)

    def test_duration(self):
        self.assertAlmostEqual(self.ld.duration, 2015.15, delta=0.02)

    def test_only_requested_loaded(self):
        self.assertTrue(self.ld.channels["SPEED"].values)
        # GEAR 没请求，表里仍在，但没解包
        self.assertIn("GEAR", self.ld.channels)
        self.assertFalse(self.ld.channels["GEAR"].values)
        self.assertEqual(self.ld.channels["GEAR"].count, 40303)

    def test_bad_file(self):
        with self.assertRaises(Exception):
            LdFile("Z:/definitely/not/here.ld")


if __name__ == "__main__":
    unittest.main()
