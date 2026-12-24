"""Offline checks for parallel research modules; no credentials or network."""
import importlib.util
from pathlib import Path
import unittest
try:
    import numpy as np
    import requests  # noqa: F401
    import scipy  # noqa: F401
except ImportError as exc:
    raise unittest.SkipTest("SAR research dependencies: sar-research-tests.yml") from exc


def load(name):
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).resolve().parents[1] / "scripts" / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ParallelResearchTests(unittest.TestCase):
    def test_comparator_domain_and_symmetry(self):
        m = load("sar_core_cmod5n")
        v = m.forward([8, 8, 8, 8, 0, 51, 8, 8, np.nan],
                      [0, 90, 180, 90, 0, 0, 181, 0, 90],
                      [45, 45, 45, 45, 45, 45, 45, 67, 45])
        self.assertTrue(np.all(np.isfinite(v[:4]) & (v[:4] > 0)))
        self.assertGreater(v[0], v[1])
        self.assertEqual(v[1], v[3])
        self.assertTrue(np.isnan(v[4:]).all())

    def test_catalog_grouping_is_geometry_specific(self):
        m = load("alp_sar_catalog")
        def candidate(pid, platform, orbit, direction, slice_no):
            attrs = {"relativeOrbitNumber": orbit, "orbitDirection": direction,
                     "sliceNumber": slice_no}
            return {"Id": pid, "Name": platform + "_IW_GRDH_1SDV_X.SAFE",
                    "Attributes": [{"Name": k, "Value": v} for k, v in attrs.items()],
                    "ContentDate": {"Start": "2026-12-01T05:00:00Z"}}
        rows = [candidate("a", "S1C", 37, "DESCENDING", 24),
                candidate("b", "S1C", 37, "DESCENDING", 24),
                candidate("c", "S1A", 37, "DESCENDING", 24),
                candidate("d", "S1C", 37, "ASCENDING", 24),
                candidate("e", "S1C", 37, "DESCENDING", 25),
                candidate("f", "S1C", None, "DESCENDING", 24)]
        groups, rejected = m.groups(rows)
        self.assertEqual(sorted(g["candidate_count"] for g in groups), [1, 1, 1, 2])
        self.assertEqual(rejected[0]["id"], "f")
        self.assertTrue(all(p["snow_state"] == "UNKNOWN" for g in groups for p in g["products"]))

    def test_catalog_query_constraints(self):
        m = load("alp_sar_catalog")
        q = m.query(m.AOIS["cerdanya"], "2026-10-01", "2026-12-22")
        self.assertIn("IW_GRDH_1SDV", q["$filter"])
        self.assertIn("not contains(Name,'_COG')", q["$filter"])
        self.assertIn("ContentDate/Start lt 2026-12-22", q["$filter"])
        self.assertEqual(q["$expand"], "Attributes")


if __name__ == "__main__":
    unittest.main()
