import json
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import nasa_lst_snow as n  # noqa: E402

DAY = "2015-04-09T12:15:00"
RESULT = n.trial.pilot.ROOT/"docs/datos/geo-obs/nasa-lst-snow-20261225.json"


def reading(station, variable, value, state="V"):
    return {"codi_estacio": station, "codi_variable": variable, "valor_lectura": str(value), "codi_estat": state}


def pixel(date, kind, lst, air=5.):
    return {"date": date, "id": "Z3", "kind": kind, "lst_c": lst, "air_c": air}


class SnowTests(unittest.TestCase):
    def test_only_high_stations_with_measured_deep_snow_count(self):
        rows = [reading("A", "38", 900), reading("A", "32", 5), reading("B", "38", 0), reading("B", "32", 5),
                reading("C", "38", 900, "T"), reading("C", "32", 5), reading("D", "38", 900), reading("E", "38", 900), reading("E", "32", 5)]
        asked = []

        def get(resource, query):
            asked.append(query["$where"])
            return rows
        points = [(DAY, i, alt, "NEAR", -4.) for i, alt in (("A", 2200), ("B", 2200), ("C", 2200), ("D", 2200), ("E", 1200), ("F", 2200))]
        points += [(DAY, "A", 2200, "CLOUD", -4.), (DAY, "A", 2200, "NEAR", None)]
        self.assertEqual(n.on_snow(points, get), [{"date": "2015-04-09", "id": "A", "kind": "NEAR", "lst_c": 1., "air_c": 5.}])
        self.assertEqual(len(asked), 1)
        self.assertIn("2015-04-09T12:00:00.000", asked[0])

    def test_snow_to_snow_needs_both_kinds_on_the_same_date(self):
        pixels = [pixel(f"d{i}", k, v) for i in range(6) for k, v in (("CLEAN", -1.), ("NEAR", 1.))]
        out = n.analyse(pixels+[pixel("d9", "NEAR", 50.)])
        self.assertEqual((out["snow_to_snow"]["mean_shift_c"], out["snow_to_snow"]["interval90_c"], len(out["snow_to_snow"]["dates"])), (2., [2., 2.], 6))
        self.assertIsNone(n.analyse(pixels[:4])["snow_to_snow"]["interval90_c"])
        self.assertIsNone(n.analyse([])["snow_to_snow"]["mean_shift_c"])

    def test_melting_excludes_cold_air_where_snow_may_be_below_zero(self):
        out = n.analyse([pixel("a", "NEAR", -9., 1.), pixel("a", "NEAR", 1.), pixel("a", "NEAR", 6.)])
        self.assertEqual(out["melting"]["NEAR"], {"n": 2, "median_c": 3.5, "mae_c": 3.5, "within_tolerance": 1, "max_c": 6.})
        self.assertEqual((out["melting"]["CLEAN"], out["above_zero"]), ({"n": 0}, {"CLEAN": 0, "NEAR": 1}))

    def test_forest_contrast_counts_stations_and_keeps_altitude_control(self):
        terrain = {i: {"altitude_m": alt, "tree_pct": tree} for i, alt, tree in
                   (("A", 2250, 0), ("B", 2500, 5), ("C", 2400, 1), ("D", 2230, 40), ("E", 1900, 60), ("M", 2250, 15))}
        pixels = [{**pixel("d", "NEAR", v), "id": i} for i, v in (("A", 1.), ("B", 0.), ("C", 2.), ("D", 8.), ("D", 10.), ("E", 7.), ("M", 99.), ("Q", 99.))]
        out = n.by_forest(pixels+[{**pixel("d", "NEAR", 99., 0.), "id": "A"}, {**pixel("d", "CLEAN", 99.), "id": "A"}], terrain)
        self.assertEqual(out["stations"], {"TREELESS": {"A": 1., "B": 0., "C": 2.}, "FOREST": {"D": 9., "E": 7.}})
        self.assertEqual((out["difference_c"], out["permutation_p"]), (7., .1))
        self.assertEqual({k: v["n"] for k, v in out["same_altitude"].items()}, {"TREELESS": 1, "FOREST": 2})
        self.assertIsNone(n.by_forest([], terrain)["permutation_p"])

    def test_reference_uses_clear_and_warm_noons_only(self):
        noon = datetime(2015, 4, 9, 11, 30)
        label = noon+timedelta(hours=1, minutes=15)
        sun = .85*1361*n.review.solar_cosine(noon, *n.trial.pilot.WFJ)
        good = {"ISWR": sun, "TSS": 273.15, "TA": 279.15}
        rows = [(label, good), (label, {**good, "TA": 275.15, "TSS": 260.}), (label, {**good, "ISWR": sun*.3, "TSS": 260.}), (label, {**good, "TSS": None})]
        self.assertEqual(n.reference(rows)["n"], 1)

    def test_inputs_must_be_the_evaluated_passes(self):
        with self.assertRaises(ValueError):
            n.from_trial({"selection_sha256": "x", "station_differences": []}, [])
        g = [{"overpass_utc": DAY, "stations": [{"id": "A", "kt": .85, "spread": .01}, {"id": "B", "kt": .3, "spread": .01}]}]
        line = "STATIONS "+DAY+' [["A", 2200, 0.85, "NEAR", 1.0], ["B", 2200, 0.3, "NEAR", 1.0]]'
        self.assertEqual(n.from_review(["WFJ x", line], g), [(DAY, "A", 2200, "NEAR", 1.)])
        with self.assertRaises(ValueError):
            n.from_review([], g)

    def test_published_result_is_marked_exploratory_and_uses_the_current_rule(self):
        doc = json.loads(RESULT.read_bytes())
        self.assertEqual((doc["exploratory"], doc["rule"]), (True, n.RULE))
        terrain = json.loads(n.TERRAIN.read_bytes())["stations"]
        self.assertLessEqual({i for g in doc["forest"]["stations"].values() for i in g}, set(terrain))
        self.assertGreater(doc["snow_to_snow"]["interval90_c"][1], n.RULE["tolerance_c"])


if __name__ == "__main__":
    unittest.main()
