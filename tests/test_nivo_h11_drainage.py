import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
if importlib.util.find_spec("numpy") is None:
    raise unittest.SkipTest("requires numpy; mandatory in nivo-h11-drainage.yml")
import nivo_h11_drainage as d  # noqa: E402
import nivo_h11_melt as melt  # noqa: E402
from alp_surface_energy import LF  # noqa: E402
from geo_obs_h11_hydraulic_skin import hydraulic  # noqa: E402


def series(days=6, **changes):
    v = {"TA": 280.15, "RH": .6, "VW": 3., "ISWR": 500., "OSWR": 300., "ILWR": 300., "PSUM": 0., "HS": 1.,
         "TSS": 273.15, "SWE_M": 450., "LYSI": .5, **changes}
    t = datetime(2010, 5, 10, 1)
    return [(t+timedelta(minutes=30*i), dict(v)) for i in range(48*days+1)]


class DrainageTests(unittest.TestCase):
    def test_published_conductivity_order_of_magnitude(self):
        # r = 0.5 mm, 450 kg/m3: 3 r^2 exp(-5.85) = 2.16e-9 m2, i.e. about 1.2e-2 m/s at 0 C.
        self.assertAlmostEqual(d.conductivity(450., .5)/1.18e-2, 1, places=1)
        self.assertAlmostEqual(d.conductivity(450., .5)/d.conductivity(450., .25), 4)

    def test_same_scheme_as_the_solver_when_conductivity_matches(self):
        layers = [{"mass_kg_m2": 45., "depth_m": .1, "conductivity_w_m_k": .3, "enthalpy_j_m2": w*LF} for w in (9., 5., 7.)]
        for x in layers:
            ice = x["mass_kg_m2"]-x["enthalpy_j_m2"]/LF
            one = [{**x}]
            mine = d.drainage(.5)(one, 30.)
            base = hydraulic(one, 30., ksat=d.conductivity(ice/x["depth_m"], .5))
            self.assertAlmostEqual(mine[2], base[2], places=12)
        new, flow, out = d.drainage(.5)(layers, 30.)
        self.assertAlmostEqual(sum(x["mass_kg_m2"] for x in layers)-sum(x["mass_kg_m2"] for x in new), out)
        self.assertAlmostEqual(sum(x["enthalpy_j_m2"] for x in layers)-sum(x["enthalpy_j_m2"] for x in new), LF*out, places=4)
        self.assertEqual(flow[-1], out)

    def test_instant_reference_conserves_and_pays_cold_content(self):
        wet = {"mass_kg_m2": 45., "depth_m": .1, "conductivity_w_m_k": .3, "enthalpy_j_m2": 9*LF}
        cold = {**wet, "enthalpy_j_m2": -45.*melt.CI*10}
        for column in ([wet, wet], [wet, cold], [cold, wet]):
            new, flow, out = d.instant(column, 30.)
            self.assertAlmostEqual(sum(x["mass_kg_m2"] for x in column)-sum(x["mass_kg_m2"] for x in new), out)
            self.assertAlmostEqual(sum(x["enthalpy_j_m2"] for x in column)-sum(x["enthalpy_j_m2"] for x in new), LF*out, places=4)
        self.assertGreater(d.instant([wet, wet], 30.)[2], d.instant([wet, cold], 30.)[2])
        self.assertGreaterEqual(d.instant([wet, wet], 30.)[2], d.drainage(.5)([wet, wet], 30.)[2])

    def test_replay_drains_a_ripe_metre_only_with_published_conductivity(self):
        seq = series(2, ISWR=200., OSWR=120.)  # moderate steady melt: the old front needs more than two days
        runs = {law: d.job(({"start_utc": "x", "year": 2010}, seq, 48, 450., "RIPE", law)) for law in d.RUNS}
        self.assertTrue(all(r["complete"] for r in runs.values()))
        self.assertGreater(runs["CALONNE"]["runoff_mm"], 10*max(.1, runs["FIXED_1E-4"]["runoff_mm"]))
        self.assertEqual(len(runs["CALONNE"]["runoff_3h_mm"]), 8)
        self.assertAlmostEqual(sum(runs["CALONNE"]["runoff_3h_mm"]), runs["CALONNE"]["runoff_mm"])
        self.assertLess(runs["CALONNE_COLD"]["runoff_mm"], runs["CALONNE"]["runoff_mm"])

    def test_initial_state_uses_only_earlier_runoff(self):
        rows = series()
        self.assertEqual(d.initial_state(rows, 100), "RIPE")
        dry = [(t, {**v, "LYSI": 0. if i <= 100 else 9.}) for i, (t, v) in enumerate(rows)]
        self.assertEqual(d.initial_state(dry, 100), "COLD")

    def test_window_targets_and_sensor_bounds(self):
        rows = [(t, {**v, "LYSI": 1. if i > 200 else .25}) for i, (t, v) in enumerate(series())]
        seq, lead, before, during = d.window(rows, 200)
        self.assertEqual((len(seq), lead, sum(before), sum(during)), (145, 96, 12., 48.))
        self.assertEqual((seq[lead][0], seq[-1][0]), (rows[200][0], rows[248][0]))
        rows[150][1]["RH"] = rows[220][1]["RH"] = 1.05
        d.window(rows, 200)
        rows[150][1]["RH"] = 1.2
        with self.assertRaises(ValueError):
            d.window(rows, 200)

    def test_missing_depth_only_matters_at_the_start(self):
        rows = series()
        rows[150][1]["HS"] = None
        self.assertEqual(d.window(rows, 200)[1], 96)
        rows[104][1]["HS"] = None
        self.assertEqual(d.window(rows, 200)[1], 97)

    def test_selection_ignores_runoff_amount(self):
        wet, dry = series(30), series(30, LYSI=0.)
        self.assertEqual(d.choose(wet, []), d.choose(dry, []))
        picked, _ = d.choose(wet, [])
        self.assertTrue(picked)
        start = datetime.fromisoformat(picked[0]["start_utc"]).replace(tzinfo=None)+timedelta(hours=1)
        again, _ = d.choose(wet, [(start, start+timedelta(days=1), "used")])
        self.assertNotIn(picked[0]["start_utc"], [w["start_utc"] for w in again])

    def test_primary_needs_both_tests_and_enough_windows(self):
        def result(planned=6, broken=None, instant=(9., *[0.]*7)):
            t, r = {}, []
            for y in range(6):
                t[str(y)] = {"year": y, "observed_mm": 10., "previous_mm": 10., "degree_day_mm": 10.,
                             "observed_3h_mm": [1.25]*8, "previous_3h_mm": [1.25]*8}
                for law in d.RUNS:
                    blocks = list(instant) if law == "INSTANT" else [0. if law == "FIXED_1E-4" else 9/8]*8
                    r.append({"start_utc": str(y), "law": law, "complete": law != broken, "runoff_mm": sum(blocks), "runoff_3h_mm": blocks})
            return d.compare(r, t, planned)
        self.assertEqual(result()["primary_result"], "MET")
        self.assertEqual(result(instant=[1.25]*8)["primary_result"], "NOT_MET")
        self.assertEqual(result(planned=7)["primary_result"], "UNKNOWN")
        # A failed sensitivity run neither removes windows nor decides the result.
        self.assertEqual(result(broken="CALONNE_COLD")["primary_result"], "MET")
        self.assertEqual(result(broken="INSTANT")["primary_result"], "UNKNOWN")
        self.assertAlmostEqual(result()["secondary"]["24h DEGREE_DAY"]["mean"], 1.)

    def test_evaluate_refuses_changed_code_or_protocol(self):
        frozen = {"source_member_sha256": d.sha(b"x"), "protocol": d.PROTOCOL, "code_sha256": d.fingerprints(), "windows": []}
        for change in ({"code_sha256": {}}, {"protocol": {}}):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/"m.json"
                path.write_text(json.dumps({**frozen, **change}))
                with mock.patch.object(d, "MANIFEST", path), mock.patch.object(d, "source", lambda _: b"x"), \
                        mock.patch.object(d, "observations", lambda _: (None, None, [])), \
                        mock.patch.object(sys, "argv", ["x", "evaluate", "--archive", "a", "--out", str(Path(tmp)/"o")]):
                    with self.assertRaisesRegex(ValueError, "after freezing"):
                        d.main()

    def test_frozen_manifest_matches_protocol_and_is_disjoint(self):
        manifest = json.loads(d.MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(manifest["protocol"], d.PROTOCOL)
        new = [datetime.fromisoformat(w["start_utc"]) for w in manifest["windows"]]
        old = [datetime.fromisoformat(w["start_utc"]) for w in json.loads(melt.WINDOWS.read_text(encoding="utf-8"))["windows"]]
        self.assertGreater(min(abs(a-b) for a in new for b in old), timedelta(days=4))
        self.assertTrue(all(x.month in (5, 6) for x in new))
        self.assertFalse(any("lysi" in k or "runoff" in k for w in manifest["windows"] for k in w))


if __name__ == "__main__":
    unittest.main()
