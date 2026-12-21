"""Offline audit of the frozen SAT snow-pairs receipt (run 50811245756).

No acquisition, spatial regridding, causal attribution or operational scoring.
All confusion fractions are conditional on EACH pair's common valid area.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import unittest

SOURCE_SHA256 = "a847b4d8d6bf594305edfa897f691deb6c2dbd7eece1f65f3309dc25aee78014"
DAYS = {"2026-01-15", "2026-02-15", "2026-03-15", "2026-04-15"}
REGIONS = {"cerdanya", "andorra", "capcir"}
SENSORS = {"VNP10A1", "MOD10A1", "MYD10A1"}
PAIRS = {"VNP10A1-MOD10A1", "VNP10A1-MYD10A1", "MOD10A1-MYD10A1"}
EPS = 1e-9


def number(value, lower, upper):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or not lower-EPS <= value <= upper+EPS):
        raise ValueError("invalid numeric support")
    return min(upper, max(lower, float(value)))


def directional(left, right, different):
    """Recover the four area fractions from binary marginals and disagreement."""
    l, r, d = (number(v, 0, 1) for v in (left, right, different))
    parts = {
        "both_detect": (l+r-d)/2,
        "left_only": (d+l-r)/2,
        "right_only": (d+r-l)/2,
        "neither_detect": 1-(l+r+d)/2,
    }
    return {k: number(v, 0, 1) for k, v in parts.items()}


def support(row, cells):
    area = number(row["equivalent_cells"], 0, cells)
    coverage = number(row["coverage"], 0, 1) if cells else None
    if cells and abs(coverage-area/cells) > EPS:
        raise ValueError("coverage mismatch")
    if not cells and row["coverage"] is not None:
        raise ValueError("empty denominator")
    out = {"equivalent_cells": area, "coverage": coverage, "thresholds": {}}
    for t in (1, 40):
        v = [row[k+str(t)] for k in ("left", "right", "different")]
        if not area:
            if any(x is not None for x in v):
                raise ValueError("detection without support")
            out["thresholds"][str(t)] = None
        else:
            p = directional(*v)
            out["thresholds"][str(t)] = dict(p, disagreement=v[2])
    if area and (row["left40"] > row["left1"]+EPS or row["right40"] > row["right1"]+EPS):
        raise ValueError("nonmonotone detection threshold")
    return out


def audit(rows):
    if not isinstance(rows, list) or len(rows) != len(DAYS) or {r["day"] for r in rows} != DAYS:
        raise ValueError("unexpected date roster")
    result = {}
    for r in rows:
        if set(r["areas"]) != REGIONS or set(r["sha256"]) != SENSORS:
            raise ValueError("unexpected region or sensor roster")
        for digest in r["sha256"].values():
            if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
                raise ValueError("invalid source digest")
        regions = {}
        for name, pairs in r["areas"].items():
            if set(pairs) != PAIRS:
                raise ValueError("unexpected pair roster")
            region = {}
            denominators = set()
            for pair, p in pairs.items():
                cells = p["cells"]
                if isinstance(cells, bool) or not isinstance(cells, int) or cells < 0:
                    raise ValueError("invalid area denominator")
                denominators.add(cells)
                partial, complete = (support(p[k], cells) for k in ("partial", "complete"))
                if complete["equivalent_cells"] > partial["equivalent_cells"]+EPS:
                    raise ValueError("complete area exceeds partial")
                region[pair] = dict(cells=cells, partial=partial, complete=complete)
            if len(denominators) != 1:
                raise ValueError("inconsistent geographic denominator")
            regions[name] = region
        result[r["day"]] = regions
    return {"source_sha256": SOURCE_SHA256, "source_run": 50811245756,
            "operational": False, "causal_attribution": False,
            "common_support": "pair-specific; not triple intersection",
            "days": result}


class Tests(unittest.TestCase):
    def test_direction(self):
        p = directional(.7, .4, .5)
        for key, expected in zip(("both_detect","left_only","right_only","neither_detect"), (.3,.4,.1,.2)):
            self.assertAlmostEqual(p[key], expected)
        self.assertAlmostEqual(sum(p.values()), 1)
    def test_impossible(self):
        for args in ((.9,.1,.1), (.9,.9,.9), (float("nan"),.2,.2), (True,.2,.2)):
            with self.assertRaises(ValueError):
                directional(*args)
    def test_empty(self):
        r = {"equivalent_cells":0, "coverage":0, **{k+str(t):None for k in ("left","right","different") for t in (1,40)}}
        self.assertIsNone(support(r, 10)["thresholds"]["1"])
        r["left1"] = 0
        with self.assertRaises(ValueError):
            support(r, 10)
    def test_coverage(self):
        r = {"equivalent_cells":2, "coverage":.3}
        with self.assertRaises(ValueError):
            support(r, 10)
    def test_threshold(self):
        r = {"equivalent_cells":5, "coverage":.5, "left1":.2, "right1":.2, "different1":0,
             "left40":.3, "right40":.3, "different40":0}
        with self.assertRaises(ValueError):
            support(r, 10)
    def test_roster(self):
        with self.assertRaises(ValueError):
            audit([])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", nargs="?", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
        raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
    if args.receipt is None:
        parser.error("private receipt required")
    raw = args.receipt.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise SystemExit("frozen receipt SHA-256 mismatch")
    print(json.dumps(audit(json.loads(raw)), sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
