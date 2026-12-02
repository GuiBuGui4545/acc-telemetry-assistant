from __future__ import annotations

import unittest
from unittest.mock import patch

from baselines import (FRAG_SEGMENTS, FRAG_TOP_MS, FRAG_TOP_STR, FRAG_VALID, MISA,
                       MISA_EARLY, MISA_FRAG, MISA_MID, MISA_SEGMENTS,
                       MISA_TOP3_MS, MISA_TOP3_STR, MISA_VALID, NURB,
                       NURB_SEGMENTS, NURB_TOP3_MS, NURB_TOP3_STR, NURB_VALID,
                       require)

from accre.analysis import MultiTrackError, NoValidLaps, analyze
from accre.channels import resample
from accre.lap import LapScan, find_laps
from accre.ld_reader import LdFile
from accre.track import lookup_track


class TestSamples(unittest.TestCase):
    def _run(self, path):
        require(path)
        return analyze([path])

    def test_misano(self):
        res = self._run(MISA)
        self.assertEqual(res.track["key"], "misano")
        self.assertEqual(len(res.sources), 1)
        self.assertEqual(res.sources[0]["segments"], MISA_SEGMENTS)
        self.assertEqual(res.sources[0]["valid_laps"], MISA_VALID)
        self.assertEqual([l.dur_ms for l in res.laps], MISA_TOP3_MS)
        self.assertEqual([l.dur_str for l in res.laps], MISA_TOP3_STR)
        self.assertEqual([l.color for l in res.laps],
                         ["#A78BFA", "#34D399", "#FACC15"])
        self.assertGreater(res.axis[-1], 4000)

    def test_nurburgring(self):
        res = self._run(NURB)
        self.assertEqual(res.sources[0]["segments"], NURB_SEGMENTS)
        self.assertEqual(res.sources[0]["valid_laps"], NURB_VALID)
        self.assertEqual([l.dur_ms for l in res.laps], NURB_TOP3_MS)
        self.assertEqual([l.dur_str for l in res.laps], NURB_TOP3_STR)

    def test_fragment_single_lap(self):
        res = self._run(MISA_FRAG)
        self.assertEqual(res.sources[0]["segments"], FRAG_SEGMENTS)
        self.assertEqual(len(res.laps), FRAG_VALID)
        self.assertEqual(res.laps[0].dur_ms, FRAG_TOP_MS)
        self.assertEqual(res.laps[0].dur_str, FRAG_TOP_STR)


class TestDedupAndErrors(unittest.TestCase):
    def test_same_session_rewrites_merge(self):
        for p in (MISA_EARLY, MISA_MID, MISA):
            require(p)
        res = analyze([MISA_EARLY, MISA_MID, MISA])
        self.assertEqual(len(res.sources), 1)
        self.assertEqual(res.sources[0]["name"], MISA.name)
        self.assertEqual(len(res.sources[0]["merged_from"]), 2)
        self.assertEqual([l.dur_ms for l in res.laps], MISA_TOP3_MS)
        self.assertTrue(any(w["code"] == "duplicate_sessions" for w in res.warnings))

    def test_multi_track_rejected(self):
        require(MISA)
        require(NURB)
        with self.assertRaises(MultiTrackError):
            analyze([MISA, NURB])

    def test_no_valid_laps(self):
        require(MISA)
        empty = LapScan(bounds=[0.0, 1.0], segments=[], valid=[],
                        warnings=[], track_length_m=4226)
        with patch("accre.analysis.find_laps", return_value=empty):
            with self.assertRaises(NoValidLaps):
                analyze([MISA])


class TestFallback(unittest.TestCase):
    def test_unknown_track_fallback(self):
        require(MISA)
        ld = LdFile(str(MISA), load_only=("TIME", "SPEED", "THROTTLE", "BRAKE"))
        uni = resample(ld)
        scan = find_laps(ld, uni, track_length_m=None)
        self.assertGreaterEqual(len(scan.valid), 1)
        self.assertTrue(any(w["code"] == "unknown_track" for w in scan.warnings))

    def test_known_track_warnings(self):
        require(MISA)
        ld = LdFile(str(MISA), load_only=("TIME", "SPEED", "THROTTLE", "BRAKE"))
        uni = resample(ld)
        scan = find_laps(ld, uni, lookup_track("misano")["length_m"])
        codes = {w["code"] for w in scan.warnings}
        self.assertIn("multi_lap_segments", codes)
        self.assertIn("partial_segments", codes)


if __name__ == "__main__":
    unittest.main()
