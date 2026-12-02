from __future__ import annotations

import unittest

import numpy as np

from accre.distance import common_length, speed_cum, to_grid


class TestDistance(unittest.TestCase):
    def test_speed_cum_constant(self):
        v = np.full(100, 10.0)  # 10 m/s @ 10 Hz -> 9.9 s * 10 = 99 m
        cum = speed_cum(v, 10)
        self.assertEqual(len(cum), 100)
        self.assertEqual(cum[0], 0.0)
        self.assertAlmostEqual(float(cum[-1]), 99.0, places=6)
        self.assertTrue(np.all(np.diff(cum) >= 0))

    def test_negative_speed_clamped(self):
        v = np.array([10.0] * 50 + [-5.0] * 10 + [10.0] * 40)
        cum = speed_cum(v, 10)
        self.assertTrue(np.all(np.diff(cum) >= 0))

    def test_common_length(self):
        a = np.array([0.0, 100.4])
        b = np.array([0.0, 99.9])
        self.assertEqual(common_length([a, b]), 99)

    def test_to_grid(self):
        cum = np.linspace(0, 100, 101)
        ch = {"speed": np.linspace(0, 50, 101)}
        grid, out = to_grid(cum, ch, 100)
        self.assertEqual(len(grid), 101)
        self.assertEqual(len(out["speed"]), 101)
        self.assertAlmostEqual(float(grid[-1]), 100.0)
        self.assertAlmostEqual(float(out["speed"][-1]), 50.0)

    def test_too_short(self):
        with self.assertRaises(ValueError):
            common_length([np.array([0.0, 0.4])])


if __name__ == "__main__":
    unittest.main()
