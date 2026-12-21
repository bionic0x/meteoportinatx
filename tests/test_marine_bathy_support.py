"""Synthetic native support tests, no provider data."""
import math
import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from marine_bathy_support import (Cell, DOI, STEP, centre, classify, scenarios,
                                  source_candidate, trace)  # noqa: E402


class SupportTests(unittest.TestCase):
    def setUp(self):
        self.cell = Cell(-20, 0, 3, 10, 1, -22, -18)
        self.start = centre(23100, 35930)
        self.end = centre(23100, 35933)

    def test_quality_fail_closed(self):
        cases = [(self.cell, "B3"), (replace(self.cell, flag=1), "B1"),
                 (replace(self.cell, stdev=None), "B2"),
                 (replace(self.cell, flag=127), "B0"),
                 (replace(self.cell, count=0), "B0"),
                 (replace(self.cell, elevation=0), "B0"),
                 (replace(self.cell, elevation=float("nan")), "B0"),
                 (replace(self.cell, cdi_index=-1), "B2")]
        for cell, quality in cases:
            self.assertEqual(classify(cell)["quality"], quality)
            self.assertFalse(classify(cell)["source_verified"])
            self.assertIsNone(classify(cell)["independent_wet_mask"])

    def test_source_identity(self):
        record = {"doi": DOI, "subset_sha256": "a"*64, "row": 23100,
                  "col": 35930, "cdi_index": 10, "source_type": "CDI",
                  "source_id": "synthetic-only", "lookup_sha256": "b"*64}
        result = source_candidate(self.cell, 23100, 35930, record, subset_sha256="a"*64)
        self.assertEqual(result["status"], "IDENTITY_MATCH_CANDIDATE")
        self.assertFalse(result["source_verified"])
        for key, value in (("doi", "other"), ("row", 23101), ("cdi_index", 11),
                           ("subset_sha256", "c"*64), ("lookup_sha256", "unknown")):
            result = source_candidate(self.cell, 23100, 35930,
                                      {**record, key: value}, subset_sha256="a"*64)
            self.assertEqual(result["status"], "UNKNOWN")

    def test_trace_order_and_length(self):
        t = trace(self.start, self.end)
        self.assertEqual([(p["row"], p["col"]) for p in t["cells"]],
                         [(23100, c) for c in range(35930, 35934)])
        self.assertAlmostEqual(t["bearing_deg_approx"], 90)
        self.assertAlmostEqual(sum(p["crossed_length_m_approx"] for p in t["cells"]),
                               t["length_m_approx"], places=8)
        reverse = trace(self.end, self.start)
        self.assertEqual([p["col"] for p in reverse["cells"]], [35933, 35932, 35931, 35930])

    def test_diagonal_and_edge(self):
        diagonal = trace(self.start, centre(23103, 35933))
        self.assertEqual([(p["row"], p["col"]) for p in diagonal["cells"]],
                         [(23100+i, 35930+i) for i in range(4)])
        with self.assertRaises(ValueError):
            trace((self.start[0]+STEP/2, self.start[1]),
                  (self.end[0]+STEP/2, self.end[1]))
        with self.assertRaises(ValueError):
            trace(self.start, self.start)
        with self.assertRaises(ValueError):
            trace(self.start, (0, 0))

    def test_sensitivity_and_gap(self):
        t = trace(self.start, self.end)
        keys = [(p["row"], p["col"]) for p in t["cells"]]
        cells = {key: self.cell for key in keys}
        mask = {key: True for key in keys}
        r = scenarios(t, cells, mask, [0, 1])
        self.assertEqual(len(r["scenarios"]), 6)
        self.assertEqual([s["depths_m"][0] for s in r["scenarios"]], [22, 20, 18, 23, 21, 19])
        self.assertFalse(r["operational"])
        self.assertFalse(r["wet_mask_independence_verified_by_module"])
        mask[keys[1]] = False
        r = scenarios(t, cells, mask, [0])
        self.assertEqual(r["scenarios"][0]["depths_m"], [22, None, None, None])
        self.assertEqual(r["scenarios"][0]["status"], "PARTIAL")
        self.assertEqual(r["scenarios"][0]["stop_reason"], "INDEPENDENT_WET_SUPPORT_REQUIRED")
        self.assertEqual(scenarios(t, cells, {}, [0])["scenarios"][0]["status"], "UNKNOWN")
        with self.assertRaises(ValueError):
            scenarios(t, cells, mask, [math.nan])
        with self.assertRaises(ValueError):
            scenarios(t, cells, mask, [0], datum="MSL")


if __name__ == "__main__":
    unittest.main()
