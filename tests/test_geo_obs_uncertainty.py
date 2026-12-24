"""Uncertainty components stay separate, closed on their inputs and honest about missing support."""
import json
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo_obs_catalogue_crosswalk as cross  # noqa: E402
import geo_obs_uncertainty as u  # noqa: E402


class Components(unittest.TestCase):
    def test_missing_data_widens_and_zero_support_is_null(self):
        self.assertEqual(u.missing_bounds(2, 3, 10), [0.2, 0.5])
        self.assertEqual(u.missing_bounds(0, 10, 10), [0.0, 1.0])
        self.assertIsNone(u.missing_bounds(0, 0, 0))
        for bad in ((-1, 0, 10), (6, 5, 10), (None, 0, 10), (float("nan"), 0, 10)):
            with self.assertRaises(ValueError):
                u.missing_bounds(*bad)

    def test_acquisition_is_the_unit(self):
        r = u.acquisition_range({"a": 0.1, "b": None, "c": 0.4})
        self.assertEqual((r["acquisitions"], r["with_support"], r["min"], r["max"]), (3, 2, 0.1, 0.4))
        self.assertIsNone(r["confidence_interval"])
        self.assertIsNone(u.acquisition_range({"a": 0.1})["min"])

    def test_ndsi_propagation_by_hand(self):
        p, q = {"slope": 0.0, "offset": 0.02}, {"slope": 0.1, "offset": 0.0}
        r = u.ndsi_radiometric(0.6, 0.2, p, q)
        # dN/dG = 2*0.2/0.64 = 0.625; dN/dS = -2*0.6/0.64 = -1.875; both bands contribute.
        a, b = 0.625 * 0.02, 1.875 * 0.02
        for rho, want in (("-1", a + b), ("0", math.hypot(a, b)), ("1", b - a)):
            self.assertAlmostEqual(r["u_ndsi_by_correlation"][rho], want, places=12)
        self.assertAlmostEqual(r["corner_range"][0], (0.58 - 0.22) / 0.80, places=12)
        self.assertAlmostEqual(r["corner_range"][1], (0.62 - 0.18) / 0.80, places=12)

    def test_missing_band_parameters_are_unknown_not_zero(self):
        p = {"slope": 0.05, "offset": 0.005}
        self.assertIsNone(u.ndsi_radiometric(0.6, 0.2, p, None))
        self.assertIsNone(u.ndsi_radiometric(0.6, 0.2, None, p))
        self.assertIsNone(u.ndsi_radiometric(None, 0.2, p, p))
        self.assertIsNone(u.ndsi_radiometric(0.0, 0.0, p, p))


class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = u.build()

    def test_versioned_report_is_regenerated_exactly(self):
        self.assertEqual(u.REPORT.read_text(encoding="utf-8"), u.render(self.report))

    def test_never_summed_nor_called_accuracy(self):
        self.assertIs(self.report["components_summed"], False)
        for row in self.report["streams"].values():
            self.assertIsNone(row["accuracy"])
            self.assertIsNone(row["combined_uncertainty"])
            self.assertTrue(row["unknown"])

    def test_scl_bounds_and_null_acquisition(self):
        s = self.report["streams"]["SCL_NATIVE"]
        cloudy = s["acquisitions"]["S2A:20250104T105441:R051"]
        self.assertEqual(cloudy["disagreement_bounds"], [0.0, 1.0])
        self.assertIsNone(cloudy["disagreement_on_support"])
        self.assertEqual(s["acquisition_range"]["disagreement_on_support"]["with_support"], 6)
        self.assertEqual(s["pooled"]["disagreement_bounds"], [round(791 / 30000, 9), round(6188 / 30000, 9)])

    def test_scl_groups_must_close(self):
        e = json.loads((u.DATA / u.EVIDENCE).read_bytes())
        e["evidence_refs"]["scene_acquisition_sensitivity"]["groups"]["S2A:20250104T105441:R051"][5] -= 1
        with self.assertRaises(ValueError):
            u.scl_stream(e)

    def test_fsc_width_is_the_missing_share(self):
        cases = self.report["streams"]["FSC_TCD_CLD_QA"]["cases"]
        self.assertEqual(len(cases), 6)
        for c in cases:
            for level in ("qa03", "qa01"):
                x = c[level]
                self.assertAlmostEqual(x["station_mean_fsc_undetermined_width_pp"], 100 * (1 - x["observed_support"]), places=5)
                lo, hi = x["canopy_correction_bounds_pp"]
                self.assertAlmostEqual(hi - lo, x["station_mean_fsc_undetermined_width_pp"], places=5)
        for site in self.report["streams"]["FSC_TCD_CLD_QA"]["acquisition_range_by_site"].values():
            self.assertTrue(all(r["acquisitions"] == 2 for r in site.values()))

    def test_ndsi_observation_stays_unknown(self):
        n = self.report["streams"]["NDSI"]
        self.assertIsNone(n["radiometric_observed"])
        self.assertEqual(n["radiometric_scenarios"]["status"], "SCENARIO_NOT_OBSERVATION")

    def test_stac_missing_footprints_are_not_agreement(self):
        s = self.report["streams"]["STAC_METADATA"]["stac_against_odata"]
        for kind in s.values():
            self.assertEqual((kind["geometry"]["compared"], kind["geometry"]["equal_fraction_bounds"]), (0, [0.0, 1.0]))

    def test_tampered_crosswalk_receipt_is_rejected(self):
        c = json.loads((u.DATA / u.CROSSWALK).read_bytes())
        c["rows"][0]["odata_status"] = "NOT_RETURNED"
        with self.assertRaises(ValueError):
            u.stac_stream(c, {})


def square(shift=0.0, start=0):
    ring = [[1.0 + shift, 42.0], [2.0 + shift, 42.0], [2.0 + shift, 43.0], [1.0 + shift, 43.0]]
    ring = ring[start:] + ring[:start]
    return {"type": "Polygon", "coordinates": [ring + ring[:1]]}


class CrosswalkGeometry(unittest.TestCase):
    def status(self, a, b, **kw):
        return cross.compare_geometry(a, b, **kw)["status"]

    def test_tolerance_is_explicit(self):
        self.assertEqual(self.status(square(), square(start=2)), "EQUAL_WITHIN_TOLERANCE")
        self.assertEqual(self.status(square(), square(5e-6)), "EQUAL_WITHIN_TOLERANCE")
        self.assertEqual(self.status(square(), square(5e-5)), "DIFFERENT")
        self.assertEqual(self.status(square(), square(5e-5), tolerance=1e-4), "EQUAL_WITHIN_TOLERANCE")

    def test_same_box_other_shape_is_reported(self):
        cut = square()
        cut["coordinates"][0].insert(1, [1.5, 42.2])
        for pair in ((square(), cut), (cut, square())):
            self.assertEqual(self.status(*pair), "BBOX_EQUAL_VERTICES_DIFFER")

    def test_missing_or_unusable_is_counted_as_missing(self):
        broken = {"type": "Polygon", "coordinates": [[[1, 42], [float("nan"), 42], [2, 43]]]}
        self.assertEqual(self.status(square(), None), "MISSING_STAC")
        self.assertEqual(self.status(broken, square()), "MISSING_ODATA")
        self.assertEqual(self.status(None, {"type": "Point", "coordinates": [1, 42]}), "MISSING_BOTH")

    def test_times(self):
        t = "2026-12-05T10:59:12Z"
        one = {"Start": t, "End": t}
        self.assertEqual({v["status"] for v in cross.compare_time(one, {"datetime": t}).values()}, {"EQUAL_WITHIN_TOLERANCE"})
        late = cross.compare_time(one, {"datetime": "2026-12-05T10:59:14Z"})
        self.assertEqual((late["start"]["status"], late["start"]["abs_difference_s"]), ("DIFFERENT", 2.0))
        # A single datetime cannot vouch for the end of a product covering a whole day.
        day = {"Start": "2026-12-18T00:00:00Z", "End": "2026-12-18T23:59:59Z"}
        r = cross.compare_time(day, {"datetime": "2026-12-18T00:00:00Z"})
        self.assertEqual((r["start"]["status"], r["end"]["status"]), ("EQUAL_WITHIN_TOLERANCE", "MISSING_STAC"))
        self.assertEqual(cross.compare_time(None, None)["start"]["status"], "MISSING_BOTH")

    def test_run_compares_and_counts_without_network(self):
        rows, _ = cross.load_samples(u.DATA)
        by_id = {r["id"]: r for r in rows}
        t = "2026-12-05T10:59:12Z"

        class Fake:
            telemetry = []

            def get(self, q):
                if q.startswith(cross.ODATA):
                    return {"value": [{"Id": i, "Name": r["name"], "ContentDate": {"Start": t, "End": t},
                                       "GeoFootprint": square()} for i, r in by_id.items() if i in q]}
                if not q.startswith(cross.ENDPOINTS["beta"]) or "/search?" not in q:
                    return None
                found = [r for r in rows if r["id"] in q]
                # One product is not returned and another has a displaced footprint.
                return {"features": [{"id": r["name"], "collection": cross.COLLECTIONS[r["product"]],
                                      "geometry": square(0.1 if r is rows[1] else 0.0),
                                      "properties": {"datetime": t}} for r in found if r is not rows[0]]}
        with mock.patch.object(cross, "build_opener", side_effect=AssertionError("network")):
            s = cross.run(u.DATA, Fake())["summary"]
        self.assertEqual(s["geometry"]["beta"], {"DIFFERENT": 1, "EQUAL_WITHIN_TOLERANCE": 22, "MISSING_STAC": 1})
        self.assertEqual(s["geometry"]["legacy"], {"MISSING_STAC": 24})
        self.assertEqual(s["time"]["beta"]["end"], {"EQUAL_WITHIN_TOLERANCE": 23, "MISSING_STAC": 1})


if __name__ == "__main__":
    unittest.main()
