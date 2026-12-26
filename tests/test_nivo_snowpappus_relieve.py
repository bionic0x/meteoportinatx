import hashlib
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import nivo_snowpappus_relieve as r  # noqa: E402

TERRAIN = json.loads((ROOT/"docs/datos/geo-obs/nivo-relieve-glo30-20261226.json").read_bytes())
CELLS = r.SIDE*r.SIDE


def runs(flux, extra=0.):
    """Agua coherente con un transporte dado; `extra` añade una fuga en una celda."""
    steps = (r.HOURS-1)*3600//r.STEP+1
    still = [[145.]*CELLS]*steps
    gain = [0.]*CELLS
    for a, b, rate in r.edges(flux, r.WINDS["NW"]):
        gain[a] -= rate*r.STEP/r.CELL**2*(steps-1)
        gain[b] += rate*r.STEP/r.CELL**2*(steps-1)
    last = [145.+g for g in gain]
    last[210] += extra
    dry = [[0.]*CELLS]*steps
    return ({"WSN_T_ISBA": still[:-1]+[last], "QT_TOT_ISBA": [[0.]*CELLS]+[flux]*(steps-1), "LES_ISBA": dry},
            {"WSN_T_ISBA": still, "QT_TOT_ISBA": dry, "LES_ISBA": dry})


class ReliefTests(unittest.TestCase):
    def test_terrain_and_wind(self):
        self.assertEqual(tuple(TERRAIN["zones"]), r.ZONES)
        for zone in TERRAIN["zones"].values():
            self.assertEqual({len(zone[k]) for k in ("lat", "lon", "z_m", "sx_deg")}, {CELLS})
            for wind in r.WINDS:
                blow = r.speeds(zone, wind)
                self.assertEqual({blow[k] for k in range(CELLS) if r.edge(k, 1)}, {0.})
                self.assertTrue(all(6 <= v <= 18 for k, v in enumerate(blow) if not r.edge(k, 1)))

    def test_northwest_wind_sends_snow_south_and_east(self):
        flux = [0.]*CELLS
        flux[210] = 1.
        out = {b: rate for _, b, rate in r.edges(flux, 315.)}
        self.assertEqual(set(out), {211, 190})
        self.assertAlmostEqual(out[211], r.CELL*math.sqrt(.5))
        self.assertEqual([b for _, b, _ in r.edges(flux, 0.)], [190])
        self.assertEqual([b for _, b, _ in r.edges(flux, 270.)], [211])
        with self.assertRaises(ValueError):
            r.edges([1.]*CELLS, 0.)

    def test_a_leak_is_detected_in_its_cell(self):
        flux = [0. if r.edge(k, 1) else .01 for k in range(CELLS)]
        zone = TERRAIN["zones"]["masella"]
        good, bad = (r.evaluate(*runs(flux, extra), zone, "NW") for extra in (0., 2.))
        self.assertLess(good["max_unexplained_cell_mm"], 1e-6)
        self.assertLess(good["max_same_flux_difference_mm"], 1e-6)
        self.assertAlmostEqual(bad["max_unexplained_cell_mm"], 2., places=6)
        self.assertEqual(r.verdict([bad])["mass_balance"], "FAIL")

    def test_rank_correlation(self):
        self.assertAlmostEqual(r.spearman([1, 2, 3, 4], [10, 20, 30, 400]), 1)
        self.assertAlmostEqual(r.spearman([1, 2, 2, 4], [4, 2, 2, 1]), -1)
        self.assertIsNone(r.spearman([1, 1], [1, 2]))

    def test_verdict_uses_the_frozen_rules(self):
        base = {"max_unexplained_cell_mm": .1, "unexplained_percent": .01, "max_same_flux_difference_mm": .1}
        good, weak, poor = ({**base, "rank_correlation": a, "sign_agreement": b} for a, b in ((.6, .8), (.4, .7), (.1, .5)))
        self.assertEqual(r.verdict([good]*7+[poor]*2)["pattern"], "COMPATIBLE")
        self.assertEqual(r.verdict([good]*6+[weak]*3)["pattern"], "PARTIAL")
        self.assertEqual(r.verdict([poor]*5+[good]*4)["pattern"], "INCOMPATIBLE")
        self.assertEqual(r.verdict([good]*8+[{**good, "sign_agreement": None}])["pattern"], "UNKNOWN")

    def test_our_rule_conserves_snow(self):
        out = r.ours(TERRAIN["zones"]["envalira"], "W", 145., 1.)
        self.assertAlmostEqual(sum(out), 0, places=6)
        self.assertGreaterEqual(min(out), -145)

    def test_published_result(self):
        doc = json.loads((ROOT/"docs/datos/geo-obs/nivo-snowpappus-relieve-20261226.json").read_bytes())
        raw = (ROOT/"docs/datos/geo-obs/nivo-relieve-glo30-20261226.json").read_bytes()
        self.assertEqual(doc["terrain_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertFalse(doc["validated"])
        self.assertEqual([(c["zone"], c["wind"]) for c in doc["cases"]], [(z, w) for z in r.ZONES for w in r.WINDS])
        self.assertEqual(doc["verdict"], r.verdict(doc["cases"]))
        self.assertEqual(doc["verdict"], {"mass_balance": "PASS", "same_flux": "PASS", "pattern": "PARTIAL"})
        for case in doc["cases"]:
            inside = [k for k in range(CELLS) if not r.edge(k, r.MARGIN)]
            a, b = ([case["change_mm"][who][k] for k in inside] for who in ("snowpappus", "ours"))
            self.assertAlmostEqual(r.spearman(a, b), case["rank_correlation"], delta=.005)


if __name__ == "__main__":
    unittest.main()
