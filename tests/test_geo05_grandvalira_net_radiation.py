import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_net_radiation import SIGMA, radiative_scenarios, evaluate
from geo05_grandvalira_native_decode import SHA, PARTITION_SHA, POINTS


class NetRadiationTests(unittest.TestCase):
    def test_isothermal_balance(self):
        r = radiative_scenarios(SIGMA*270**4, 0, 270, 270, .8, .8)
        self.assertAlmostEqual(r["scenario_min_w_m2"], 0)
        self.assertAlmostEqual(r["scenario_max_w_m2"], 0)

    def test_absorption_and_emissivity(self):
        r = radiative_scenarios(SIGMA*270**4-20, 100, 270, 270, .8, .6)
        c = r["scenarios"]["0.99/midpoint"]
        self.assertAlmostEqual(c["net_lw_w_m2"], -19.8)
        self.assertAlmostEqual(c["absorbed_sw_w_m2"], 30)
        self.assertAlmostEqual(c["net_radiation_mj_m2"], 10.2*.0108)
        for args in ((1, -1, 270, 270, .5, .5), (1, 1, 270, 270, 1.1, .5),
                     (1, 1, float("nan"), 270, .5, .5)):
            with self.assertRaises(ValueError):
                radiative_scenarios(*args)

    def test_decoded_contract(self):
        d = {"schema": "geo05-grandvalira-native-decode/1", "operational": False,
             "source_sha256": {"ifs": SHA, "partition": PARTITION_SHA},
             "cycle_utc": "2026-12-18T06:00:00Z",
             "interval_utc": ["2026-12-18T15:00:00Z", "2026-12-18T18:00:00Z"],
             "points": {}}
        for lat,lon,key in POINTS:
            d["points"][key] = {"lat": lat, "lon": lon,
                "steps": {"9": {"strd": 0, "ssrd": 0, "skt": 270, "asn": .8},
                          "12": {"strd": 3240000, "ssrd": 1080000, "skt": 268, "asn": .7}},
                "interval_mean_w_m2": {"strd": 300, "ssrd": 100}}
        r = evaluate(d)
        self.assertIsNone(r["actual_melt"])
        self.assertEqual(len(r["points"]), 2)
        d["points"]["1064-40"]["interval_mean_w_m2"]["strd"] = 1
        with self.assertRaises(ValueError):
            evaluate(d)
