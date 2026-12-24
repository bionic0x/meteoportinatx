import importlib.util
import json
import math
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
if importlib.util.find_spec("numpy") is None:
    raise unittest.SkipTest("requires numpy; mandatory in nivo-h11-melt.yml")
import nivo_h11_melt as m  # noqa: E402
import geo_obs_h11_hydraulic_skin as solver  # noqa: E402
from geo_obs_h11_hydraulic_skin import skin, step  # noqa: E402
import nivo_h11_remesh as r  # noqa: E402
from alp_h11_layer_enthalpy import diagnose  # noqa: E402


def warm(hours=24, psum=0., ta=280.15):
    v = {"TA": ta, "RH": .6, "VW": 3., "ISWR": 600., "OSWR": 330., "ILWR": 300., "PSUM": psum,
         "HS": 1., "TSS": 273.15, "SWE_M": None, "LYSI": 1.}
    t = datetime(2010, 5, 20, 1)
    return [(t+timedelta(minutes=30*i), dict(v)) for i in range(2*hours+1)]


class MeltTests(unittest.TestCase):
    def test_strong_melt_day_completes_and_lowers_the_surface(self):
        for state in m.PROTOCOL["states"]:
            for variant in ("MELT", "MELT_YEN"):
                run = r.replay(warm(), m.column(1., 450., state, False), "observed_sw", variant, m.solid)
                self.assertTrue(run["complete"], (state, variant, run["status"]))
                self.assertLess(run["points"][-1]["hs_m"], .95)
                self.assertGreaterEqual(run["points"][-1]["hs_m"], .3)
                self.assertLess(abs(run["mass_residual"]), 1e-8)

    def test_melt_removes_depth_in_proportion_to_ice(self):
        old = [{"mass_kg_m2": 10., "depth_m": .02, "conductivity_w_m_k": .2, "enthalpy_j_m2": 0.}]
        new = [{**old[0], "enthalpy_j_m2": 2*m.LF}]
        out = r.melt_geometry(old, new, 0.)
        self.assertAlmostEqual(out[0]["depth_m"], .016)
        self.assertAlmostEqual(diagnose(out[0])["ice_kg_m2"]/out[0]["depth_m"], 500.)
        self.assertEqual(r.melt_geometry(new, old, 0.)[0]["depth_m"], .02)

    def test_vanishing_wet_surface_is_absorbed_conservatively(self):
        wet = {"mass_kg_m2": .4, "depth_m": .001, "conductivity_w_m_k": .2, "enthalpy_j_m2": .1*m.LF}
        dry = {"mass_kg_m2": 20., "depth_m": .05, "conductivity_w_m_k": .2, "enthalpy_j_m2": -20*m.CI*5}
        out = r.remesh([wet, dry], absorb_wet_top=True)
        self.assertAlmostEqual(sum(x["enthalpy_j_m2"] for x in out), wet["enthalpy_j_m2"]+dry["enthalpy_j_m2"], places=3)
        self.assertGreater(out[0]["depth_m"], r.TOP_MIN_M)
        self.assertEqual(r.remesh([wet, dry])[0], wet)

    def test_january_variants_do_not_use_melt_geometry(self):
        self.assertTrue(all(not r.FLAGS[k][3] for k in r.VARIANTS))

    def test_rain_threshold_and_mass_balance(self):
        self.assertEqual((m.solid({"TA": 274.3}), m.solid({"TA": 274.4})), (1., 0.))
        run = r.replay(warm(3, psum=2.), m.column(1., 450., "RIPE", False), "observed_sw", "MELT", m.solid)
        self.assertTrue(run["complete"])

    def test_condensation_at_zero_closes_without_parameters(self):
        top = {"mass_kg_m2": 9., "depth_m": .02, "conductivity_w_m_k": .49, "enthalpy_j_m2": .45*m.LF}
        met = {"air_c": 4., "dewpoint_c": 2., "pressure_hpa": 750., "wind_ms": 4.}
        gap = [lw for lw in range(200, 340) if skin([top], met, 0., float(lw), 30.) is None]
        self.assertTrue(gap)
        for lw in range(200, 340):
            old, new = (skin([top], met, 0., float(lw), 30., mixed_zero=x) for x in (False, True))
            if lw not in gap:
                self.assertEqual(old, new)
                continue
            self.assertEqual((new["skin_c"], new["phase"]), (0., "MIXED_DEPOSITION_ZERO"))
            self.assertGreater(min(new["solid_vapor"], new["liquid_vapor"]), 0)
            q = step([top], met, 0., float(lw), 0., 0., 30., mixed_zero=True)
            self.assertEqual(q["status"], "COMPLETE")  # step() checks mass and energy closure

    def test_default_step_accepts_a_replaced_skin_with_the_original_signature(self):
        # geo_obs_wfj_skin_failure_audit traces skin() this way; it only runs on pushes to release.
        original, calls = solver.skin, []

        def trace(layers, met, sw, lw, dt, *, absorptivity=.2):
            calls.append(dt)
            return original(layers, met, sw, lw, dt, absorptivity=absorptivity)
        top = {"mass_kg_m2": 9., "depth_m": .02, "conductivity_w_m_k": .49, "enthalpy_j_m2": -9*m.CI*5}
        met = {"air_c": -4., "dewpoint_c": -6., "pressure_hpa": 750., "wind_ms": 4.}
        with mock.patch.object(solver, "skin", trace):
            self.assertEqual(step([top], met, 0., 250., 0., 0., 30.)["status"], "COMPLETE")
        self.assertEqual(calls, [30.])

    def test_initial_column_states(self):
        ripe, cold = m.column(1.4, 450., "RIPE", False), m.column(1.4, 450., "COLD", True)
        self.assertEqual((len(ripe), len(cold)), (28, 2))
        self.assertAlmostEqual(math.fsum(x["mass_kg_m2"] for x in ripe), 630.)
        self.assertAlmostEqual(diagnose(ripe[0])["liquid_kg_m2"]/ripe[0]["mass_kg_m2"], .05)
        self.assertAlmostEqual(diagnose(cold[0])["temperature_c"], -5.)

    def test_density_uses_only_past_observations(self):
        t = datetime(2010, 5, 20)
        rows = [(t-timedelta(days=30), {"SWE_M": 300., "HS": 1.}), (t-timedelta(days=5), {"SWE_M": 480., "HS": 1.}),
                (t, {"SWE_M": None, "HS": 1.}), (t+timedelta(days=1), {"SWE_M": 200., "HS": 1.})]
        self.assertEqual(m.density(rows, t)[0], 480.)
        self.assertEqual(m.density(rows[:1], t), (450., None))

    def test_scores_use_only_windows_completed_by_every_variant(self):
        def row(year, variant, complete=True, tss=1.):
            return {"start_utc": str(year), "year": year, "class": "X", "state": "RIPE", "variant": variant, "complete": complete,
                    "tss_pairs": {"a": (tss, 0.), **({} if variant == "MELT" else {"b": (9., 0.)})},
                    "tss_labels_without_model": int(variant == "MELT"), "initial_tss_c": 2., "hs_change_m": -.1, "observed_hs_change_m": -.05,
                    "lysi_label_sum": 1., "runoff_mm": 2.}
        runs = [row(y, v, tss=2. if v == "LEGACY" else 1.) for y in range(6) for v in m.PROTOCOL["variants"]]
        runs += [row(9, v, complete=v != "LEGACY", tss=50.) for v in m.PROTOCOL["variants"]]
        out = m.summarize(runs, "RIPE")
        self.assertEqual((out["planned"], out["common"], out["completed"]["LEGACY"]), (7, 6, 6))
        self.assertEqual(out["variants"]["MELT"]["tss"]["rmse"], 1.)
        self.assertEqual(out["window_difference_vs_legacy"]["MELT"]["tss_rmse_c"], {"windows": 6, "mean": -1., "ci95_by_year": [-1., -1.]})
        self.assertEqual(out["variants"]["LEGACY"]["tss"]["n"], 6)  # label "b" is missing in MELT
        own = out["own_support"]["MELT"]
        self.assertEqual((own["completed"], own["tss_labels_without_model"]), (7, 7))
        self.assertEqual(own["tss_rmse_minus_persistence_c"]["windows"], 7)
        self.assertAlmostEqual(own["abs_hs_error_minus_no_change_m"]["mean"], 0.)

    def test_rejected_forcing_stays_in_the_denominator(self):
        w = {"start_utc": "x", "year": 2010, "class": "X"}
        runs = [m.job((w, None, 450., "RIPE", v)) for v in m.PROTOCOL["variants"]]
        out = m.summarize(runs, "RIPE")
        self.assertEqual((out["planned"], out["common"], out["variants"]["MELT"]["tss"]["status"]), (1, 0, "UNKNOWN"))
        with self.assertRaises(ValueError):
            m.admit([(t, {**v, "ISWR": -2.}) for t, v in warm(12)][20:])  # daylight negative

    def test_frozen_selection(self):
        w = json.loads(m.WINDOWS.read_text(encoding="utf-8"))["windows"]
        self.assertEqual((len(w), len({x["start_utc"] for x in w})), (30, 30))
        self.assertTrue(all(x["positive_lysi_labels"] >= 4 and x["above_freezing_ta_labels"] >= 4 for x in w))


if __name__ == "__main__":
    unittest.main()
