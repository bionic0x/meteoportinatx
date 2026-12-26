import importlib.util
import json
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
if importlib.util.find_spec("numpy") is None:
    raise unittest.SkipTest("requires numpy; mandatory in nivo-crocus-runoff.yml")
import nivo_crocus_runoff as c  # noqa: E402
import nivo_h11_melt as melt  # noqa: E402

OBS = {"TA": 275.15, "RH": .5, "VW": 2., "ISWR": 400., "OSWR": 240., "ILWR": 280., "PSUM": 1.8, "HS": 1.5}


def runs(errors):
    """Un resultado sintético por año, con agua medida de 24 mm repartida por igual."""
    out = {}
    for year in range(2001, 2011):
        out[str(year)] = {"year": year, "observed_mm": 24., "observed_3h_mm": [3.]*8,
                          "runs": {n: {"complete": True, "runoff_mm": 24.+8*e, "runoff_3h_mm": [3.+e]*8} for n, e in errors.items()}}
    return out


class CrocusTests(unittest.TestCase):
    def test_both_models_receive_the_same_weather(self):
        start = datetime(2001, 5, 1)
        seq = [(start+timedelta(minutes=30*k), dict(OBS, TA=OBS["TA"]-(2 if k else 0))) for k in range(2)]
        met = c.weather(seq, [400., 100.])
        self.assertAlmostEqual(met["DIR_SW"][0]+met["SCA_SW"][0], 400.)
        # Por encima de 1,2 °C es lluvia; por debajo, nieve; siempre los mismos milímetros.
        self.assertAlmostEqual(met["RAIN"][0]*1800, 1.8)
        self.assertAlmostEqual(met["SNOW"][1]*1800, 1.8)
        self.assertEqual((met["SNOW"][0], met["RAIN"][1]), (0, 0))
        self.assertAlmostEqual(c.absorbed(OBS), 160.)
        self.assertAlmostEqual(c.absorbed(dict(OBS, OSWR=None)), 80.)

    def test_initial_water(self):
        self.assertAlmostEqual(c.liquid(450., "SAME"), 22.5)
        own = c.liquid(450., "FULL")
        self.assertAlmostEqual(own, .05*1000*(1-(450-own)/917))
        self.assertIn("XTSNOW = 50*273.16", c.initial(1.5, 450., "RIPE"))
        self.assertIn("XTSNOW = 50*268.16", c.initial(1.5, 450., "COLD"))

    def test_ignored_initial_water_is_restored_layer_by_layer(self):
        block = " &NATURE HSN_VEG{}P1  \nX_Y_HSNOW_VEG1  (J/m3)      \n     -0.15016500D+09\n"
        text = "".join(block.format(k+1) for k in range(50))
        value = float(c.moisten(text, 22.5).split("\n")[2].replace("D", "E"))
        self.assertAlmostEqual(value, -333700.*(450-22.5), delta=2)
        with self.assertRaises(ValueError):
            c.moisten(block.format(1), 22.5)

    def test_verdict_needs_both_starts_and_is_separate_per_error(self):
        h11 = {k: {"runoff_mm": 32., "runoff_3h_mm": [4.]*8} for k in map(str, range(2001, 2011))}

        def verdict(same, full, planned=10, broken=0):
            rows = runs({"CROCUS_SAME": same, "CROCUS_FULL": full, "CROCUS_FULL_OWN_ALBEDO": 0.})
            for k in list(rows)[:broken]:
                rows[k]["runs"]["CROCUS_SAME"] = {"complete": False, "reason": "x"}
            return c.compare(rows, h11, planned)["verdict"]
        self.assertEqual(verdict(2., 2.), {"24h": "H11_BETTER", "3h": "H11_BETTER"})
        self.assertEqual(verdict(.5, .5), {"24h": "CROCUS_BETTER", "3h": "CROCUS_BETTER"})
        self.assertEqual(verdict(2., .5)["24h"], "NOT_DISTINGUISHED")
        self.assertEqual(verdict(2., 2., broken=1)["24h"], "H11_BETTER")
        self.assertEqual(verdict(2., 2., broken=2), {"24h": "UNKNOWN", "3h": "UNKNOWN"})
        self.assertEqual(verdict(2., 2., broken=10), {"24h": "UNKNOWN", "3h": "UNKNOWN"})
        # Mismo total, horas mal repartidas: solo cambia el segundo veredicto.
        rows = runs({"CROCUS_SAME": 0., "CROCUS_FULL": 0., "CROCUS_FULL_OWN_ALBEDO": 0.})
        late = {k: {"runoff_mm": 24., "runoff_3h_mm": [0.]*4+[6.]*4} for k in rows}
        self.assertEqual(c.compare(rows, late, 10)["verdict"], {"24h": "NOT_DISTINGUISHED", "3h": "CROCUS_BETTER"})

    def test_a_failed_run_is_an_incomplete_window(self):
        with mock.patch.object(c, "simulate", side_effect=RuntimeError("OFFLINE failed")):
            self.assertEqual(c.attempt(None), {"complete": False, "reason": "RuntimeError: OFFLINE failed"})

    def test_frozen_protocol_is_readable_and_current(self):
        frozen = json.loads(c.FROZEN.read_text(encoding="utf-8"))
        self.assertEqual(frozen["protocol"], c.PROTOCOL)
        now = c.identity(c.h11.MANIFEST)
        self.assertEqual(json.loads(json.dumps(now)), now)

    def test_windows_and_start_are_the_ones_of_h11(self):
        self.assertEqual(len(json.loads(c.h11.MANIFEST.read_text())["windows"]), 74)
        self.assertEqual(c.PROTOCOL["grain_optical_diameter_m"], 1e-3)
        self.assertEqual(melt.PROTOCOL["liquid_mass_fraction_ripe"], c.h11.PROTOCOL["retention_mass_fraction"])

    def test_published_result(self):
        doc = json.loads((ROOT/"docs/datos/geo-obs/nivo-crocus-h11-20261226.json").read_bytes())
        self.assertEqual((doc["mode"], doc["protocol"], doc["operational"]), ("evaluate", c.PROTOCOL, False))
        self.assertEqual(set(doc["windows"]), {w["start_utc"] for w in json.loads(c.h11.MANIFEST.read_text())["windows"]})
        summary = c.compare(doc["windows"], {k: w["h11"] for k, w in doc["windows"].items()}, 74)
        self.assertEqual(summary["verdict"], {"24h": "NOT_DISTINGUISHED", "3h": "H11_BETTER"})
        self.assertEqual(json.loads(json.dumps(summary)), doc["summary"])
        self.assertLess(max(abs(r["balance_mm"]) for w in doc["windows"].values() for r in w["runs"].values()), .01)


if __name__ == "__main__":
    unittest.main()
