from __future__ import annotations

import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image

from baselines import MISA, require

from accre import plot, raster
from accre.analysis import analyze


def _count(tag: str, svg: str) -> int:
    root = ET.fromstring(svg)
    return len(root.findall(f".//{{http://www.w3.org/2000/svg}}{tag}"))


class TestCharts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require(MISA)
        cls.res = analyze([MISA])
        cls.charts = cls.res.charts_ui()

    def test_counts_and_colors(self):
        self.assertEqual(len(self.charts["single"]), 9)
        ids = [c["id"] for c in self.charts["single"]]
        for rank in (1, 2, 3):
            for ch in ("speed", "throttle", "brake"):
                self.assertIn(f"rank{rank}_{ch}", ids)
        overlay = self.charts["overlay"]["svg"]
        self.assertTrue(overlay.startswith("<svg"))
        self.assertEqual(_count("polyline", overlay), 9)
        for c in ("#A78BFA", "#34D399", "#FACC15"):
            self.assertIn(c, overlay)

    def test_single_svg(self):
        for c in self.charts["single"]:
            self.assertEqual(_count("polyline", c["svg"]), 1)
            self.assertTrue(c["svg"].startswith("<svg"))

    def test_card_line_widths(self):
        for c in self.charts["single"]:
            root = ET.fromstring(c["svg"])
            self.assertEqual(root.get("width"), "720")
            widths = {p.get("stroke-width") for p in root.iter(
                "{http://www.w3.org/2000/svg}polyline")}
            self.assertEqual(widths, {"2.2"})
        root = ET.fromstring(self.charts["overlay"]["svg"])
        self.assertEqual(root.get("width"), "1200")
        widths = {p.get("stroke-width") for p in root.iter(
            "{http://www.w3.org/2000/svg}polyline")}
        self.assertEqual(widths, {"1.9"})

    def test_large_chart_svg(self):
        self.assertEqual(plot.SINGLE_LARGE.w, 2850)
        self.assertEqual(plot.OVERLAY_LARGE.w, 5200)
        d = self.res.chart_svg("rank1_speed")
        root = ET.fromstring(d["svg"])
        self.assertEqual(root.get("width"), "2850")
        self.assertEqual(root.get("height"), "520")
        widths = {p.get("stroke-width") for p in root.iter(
            "{http://www.w3.org/2000/svg}polyline")}
        self.assertEqual(widths, {"1.8"})
        self.assertIn("1:36.220", d["title"])

        d = self.res.chart_svg("overlay")
        root = ET.fromstring(d["svg"])
        self.assertEqual(root.get("width"), "5200")
        self.assertEqual(root.get("height"), "800")
        polys = list(root.iter("{http://www.w3.org/2000/svg}polyline"))
        self.assertEqual(len(polys), 9)
        self.assertEqual({p.get("stroke-width") for p in polys}, {"1.8"})
        with self.assertRaises(ValueError):
            self.res.chart_svg("nope")

    def test_overlay_y_axis_alignment(self):
        root = ET.fromstring(self.charts["overlay"]["svg"])
        labels = [t for t in root.iter("{http://www.w3.org/2000/svg}text")
                  if "y-axis-label" in (t.get("class") or "")]
        self.assertEqual(len(labels), 15)  # 3 行 × 5 刻度
        xs = {t.get("x") for t in labels}
        self.assertEqual(xs, {"116.0"})   # OVERLAY_UI: ml=126 -> l-10
        rows = [t for t in root.iter("{http://www.w3.org/2000/svg}text")
                if (t.get("class") or "") == "row-label"]
        self.assertEqual(len(rows), 3)
        self.assertEqual({t.get("x") for t in rows}, {"20.0"})
        # 速度行也要有数字（修复前只有刹车行）
        texts = [t.text for t in labels]
        self.assertIn("260", texts)
        self.assertIn("100", texts)

    def test_export_sizes(self):
        with tempfile.TemporaryDirectory() as td:
            svg = plot.overlay_svg(
                self.res.axis, [l.plotlap() for l in self.res.laps],
                plot.OVERLAY_EXPORT, plot.EXPORT_STYLE)
            png = Path(td) / "o.png"
            w, h = raster.svg_to_png(svg, png, bg="#0B0D12", supersample=2)
            self.assertEqual((w, h), (3200, 1024))
            im = Image.open(png).convert("RGB")
            arr = np.asarray(im)
            bg = np.array([11, 13, 18])
            non_bg = np.any(arr != bg, axis=-1).mean()
            self.assertGreater(float(non_bg), 0.01)

            svg1 = plot.single_svg(self.res.axis, self.res.laps[0].plotlap(),
                                   "speed", plot.SINGLE_EXPORT,
                                   plot.EXPORT_STYLE)
            png1 = Path(td) / "s.png"
            w1, h1 = raster.svg_to_png(svg1, png1, bg="#0B0D12", supersample=1)
            self.assertEqual((w1, h1), (1600, 600))


class TestVariableAxis(unittest.TestCase):
    @staticmethod
    def _lap(throttle, brake):
        n = len(throttle)
        return plot.PlotLap(
            rank=1, color="#A78BFA", time_str="1:00.000", segment=1,
            source_name="synthetic.ld", speed=np.full(n, 100.0),
            throttle=np.asarray(throttle, dtype=float),
            brake=np.asarray(brake, dtype=float),
        )

    def test_corner_expands_and_context(self):
        n = 1001
        axis = np.arange(n, dtype=float)
        thr = np.r_[np.full(500, 100.0), np.zeros(501)]
        brk = np.r_[np.zeros(500), np.full(501, 100.0)]
        amap = plot.make_axis_map(axis, [self._lap(thr, brk)],
                                  base_weight=0.20, smooth_m=80)
        self.assertTrue(amap.variable)
        # 前半全油门直道被压缩；后半刹车区展开。
        self.assertLess(float(amap.map(500)), 350.0)
        self.assertGreater(float(amap.map(1000) - amap.map(500)), 600.0)
        # 弯前 40 m 的上下文宽度要明显大于纯直道，供入弯/出弯参考。
        straight = float(amap.map(300) - amap.map(260))
        context = float(amap.map(490) - amap.map(450))
        self.assertGreater(context, straight)

    def test_ticks_are_actual_and_nonuniform(self):
        n = 1001
        axis = np.arange(n, dtype=float)
        thr = np.r_[np.full(500, 100.0), np.zeros(501)]
        brk = np.r_[np.zeros(500), np.full(501, 100.0)]
        amap = plot.make_axis_map(axis, [self._lap(thr, brk)])
        ticks = amap.ticks(6)
        self.assertEqual(ticks[0][1], 0)
        self.assertEqual(ticks[-1][1], 1000)
        labels = [v for _, v in ticks]
        self.assertNotEqual(labels, [0, 200, 400, 600, 800, 1000])

    def test_linear_fallback_when_straight(self):
        n = 1001
        axis = np.arange(n, dtype=float)
        amap = plot.make_axis_map(
            axis, [self._lap(np.full(n, 100.0), np.zeros(n))])
        self.assertFalse(amap.variable)
        self.assertAlmostEqual(float(amap.map(500)), 500.0)
        self.assertEqual(amap.ticks(6)[0][1], 0)
        self.assertEqual(amap.ticks(6)[-1][1], 1000)

    def test_shared_result_axis(self):
        require(MISA)
        res = analyze([MISA])
        amap = res.axis_map
        self.assertTrue(amap.variable)
        self.assertEqual(amap.ticks(6)[0][1], 0)
        self.assertEqual(amap.ticks(6)[-1][1], int(res.axis[-1]))
        # 同一个 map 在所有单圈图上产生同一组 X 标签。
        labels = [v for _, v in amap.ticks(6)]
        for c in res.charts_ui()["single"]:
            root = ET.fromstring(c["svg"])
            texts = [t.text for t in root.iter(
                "{http://www.w3.org/2000/svg}text")
                if (t.get("class") or "") == "axis-label"]
            # 只比较完整的 6 个 X 标签中的前 5 个（末刻度让位给轴名）。
            self.assertTrue(all(str(v) in texts for v in labels[:-1]))


if __name__ == "__main__":
    unittest.main()
