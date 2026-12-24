import importlib.util
import math
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
if importlib.util.find_spec("numpy") is None:
    raise unittest.SkipTest("requires numpy; mandatory in nivo-h11-remesh.yml")
import nivo_h11_remesh as r  # noqa: E402
from alp_surface_energy import CI, LF  # noqa: E402


def layer(depth, rho, temp=-5., k=.2, liquid=0.):
    m = depth*rho
    return {"mass_kg_m2": m, "depth_m": depth, "conductivity_w_m_k": k,
            "enthalpy_j_m2": liquid*LF if liquid else m*CI*temp}


def snowfall(intervals=12, psum=2.):
    v = {"TA": 265.15, "RH": .9, "VW": 2., "ISWR": 0., "OSWR": 0., "ILWR": 240., "PSUM": psum,
         "HS": .5, "TSS": 263.15, "SWE_M": None, "LYSI": 0.}
    t = datetime(2017, 1, 3, 9, 30)
    return [(t+timedelta(minutes=30*i), dict(v)) for i in range(intervals+1)]


class RemeshTests(unittest.TestCase):
    def test_remesh_conserves_and_resolves_surface(self):
        column = [layer(.3, 150), layer(.4, 300)]
        out = r.remesh(column)
        self.assertLessEqual(out[0]["depth_m"], r.TOP_MAX_M)
        for k in ("mass_kg_m2", "depth_m", "enthalpy_j_m2"):
            self.assertAlmostEqual(sum(x[k] for x in out), sum(x[k] for x in column), delta=1e-6)

        def resistance(ls):
            return sum(x["depth_m"]/x["conductivity_w_m_k"] for x in ls)
        self.assertAlmostEqual(resistance(out), resistance(column), places=9)

    def test_budget_merges_most_similar_deep_cells(self):
        column = [layer(.01, 150)]*5+[layer(.01, 200+3*i) for i in range(90)]
        out = r.remesh(column)
        self.assertEqual(len(out), r.MAX_LAYERS)
        self.assertEqual(out[:5], column[:5])

    def test_wet_and_dry_cells_are_never_mixed(self):
        wet, dry = layer(.004, 200, liquid=.02), layer(.1, 300)
        self.assertEqual(r.dissimilarity(wet, dry), math.inf)
        self.assertEqual(r.remesh([wet, dry])[0], wet)

    def test_compaction_changes_depth_only(self):
        column = [layer(.02, 100), layer(.3, 150), layer(.3, 400)]
        out = r.compact(column, 1800)
        for a, b in zip(column, out):
            self.assertLess(b["depth_m"], a["depth_m"])
            self.assertEqual((a["mass_kg_m2"], a["enthalpy_j_m2"]), (b["mass_kg_m2"], b["enthalpy_j_m2"]))

    def test_compaction_order_of_magnitude(self):
        # 30 kg/m2 over 100 kg/m3 at -5 C: eta = 7.62e6*0.4*exp(0.5+2.3) = 5.01e7 Pa s.
        self.assertAlmostEqual(r.viscosity(100, -5, 0, .1)/5.0138e7, 1, places=3)
        out = r.compact([layer(.2, 150), layer(.1, 100)], 86400)
        self.assertAlmostEqual(out[1]["depth_m"], .1*math.exp(-9.81*30*86400/5.0138e7), places=4)

    def test_wet_warm_and_light_snow_settles_faster(self):
        base = r.viscosity(200, -10, 0, .1)
        self.assertLess(r.viscosity(200, -1, 0, .1), base)
        self.assertLess(r.viscosity(100, -10, 0, .1), base)
        self.assertLess(r.viscosity(200, 0, 2., .1), r.viscosity(200, 0, 0, .1))

    def test_compaction_never_exceeds_ice_density(self):
        out = r.compact([layer(5., 300), layer(.1, 100)], 1e9)
        self.assertLessEqual(out[1]["mass_kg_m2"]/out[1]["depth_m"], 917.0001)

    def test_snowfall_stacks_layers_instead_of_thickening_the_top(self):
        initial = [layer(.05, 250), layer(.3, 350)]
        runs = {v: r.replay(snowfall(), initial, "fixed08", v) for v in r.VARIANTS}
        for run in runs.values():
            self.assertTrue(run["complete"], run["status"])
            self.assertLess(abs(run["mass_residual"]), 1e-8)
        self.assertGreater(runs["LEGACY"]["final"]["top_layer_m"], .15)
        self.assertLessEqual(runs["REMESH"]["final"]["top_layer_m"], r.TOP_MAX_M)
        self.assertAlmostEqual(runs["REMESH"]["final"]["hs_m"], runs["LEGACY"]["final"]["hs_m"], places=2)
        self.assertLess(runs["REMESH_COMPACT"]["final"]["hs_m"], runs["REMESH"]["final"]["hs_m"])

    def test_legacy_matches_frozen_solver(self):
        import nivo_h11_sixday as frozen
        initial = [layer(.05, 250), layer(.3, 350)]
        old = frozen.replay(snowfall(), initial, "observed_sw", 0.)
        new = r.replay(snowfall(), initial, "observed_sw", "LEGACY")
        self.assertEqual([p["skin_c"] for p in old["points"]], [p["skin_c"] for p in new["points"]])
        self.assertEqual([p["hs_m"] for p in old["points"]], [p["hs_m"] for p in new["points"]])

    def test_legacy_gate_rejects_missing_or_different_control(self):
        good = [{"variant": "LEGACY", "policy": k, "complete": True, "tss": {"rmse": v}} for k, v in r.ARCHIVED_RMSE.items()]
        self.assertTrue(r.legacy_reproduced(good))
        self.assertFalse(r.legacy_reproduced(good[:1]))
        good[0]["tss"] = {"rmse": 3.9}
        self.assertFalse(r.legacy_reproduced(good))

    def test_solver_layer_limit_is_never_exceeded(self):
        column = [layer(.05, 200, liquid=.5*(i % 2)) for i in range(100)]
        self.assertLessEqual(len(r.remesh(column)), 100)

    def test_single_layer_column_has_no_interlayer_limit(self):
        for variant in r.VARIANTS:
            self.assertTrue(r.replay(snowfall(2), [layer(.3, 300)], "fixed08", variant)["complete"])

    def test_missing_or_unequal_manual_support_is_not_comparable(self):
        def run(n):
            q = {"temperature": {"n": n}, "density": {"n": 2}}
            return {"manual": [{"file": "f", "snapshot_h": "144.0", "depth": q, "height": q}]}
        self.assertTrue(r.same_manual_support([run(13), run(13)]))
        self.assertFalse(r.same_manual_support([run(13), run(12)]))
        self.assertFalse(r.same_manual_support([{"manual": []}, {"manual": []}]))

    def test_manual_comparison_reports_both_frames(self):
        column = [layer(.5, 200, -10.), layer(.5, 400, -2.)]
        m = {"depth_m": .5, "temperature": [(0., -20.), (.1, -10.), (.4, -2.)], "density": [(0., .5, 400.)]}
        out = r.against_manual(column, m)
        self.assertEqual(out["depth"]["temperature"]["n"], 2)
        self.assertAlmostEqual(out["depth"]["density"]["bias"], -200)
        self.assertAlmostEqual(out["height"]["density"]["bias"], 0)


if __name__ == "__main__":
    unittest.main()
