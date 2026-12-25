import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import nasa_surface_dates as n  # noqa: E402


def ratios(cloudy=()):
    out = {s: {} for s in ("WFJ", *n.STATIONS)}
    for d in n.season(2014):
        for k in range(10):
            t = d+timedelta(hours=10)+n.HALF*k
            for s in out:
                out[s][t] = .1 if (s, d) in cloudy else .95
    return out


class DateTests(unittest.TestCase):
    def test_identifiers_match_the_provider_format(self):
        ids = n.reading_ids("DP", 2014)
        self.assertIn("DP361003141200", ids)
        self.assertEqual(len(ids), 1100)

    def test_one_cloudy_point_discards_the_day(self):
        day = datetime(2014, 3, 7)
        for point in ("WFJ", "ZC"):
            self.assertLess(min(n.daily(ratios([(point, day)]))[day]), .2)
        gap = ratios()
        del gap["Z3"][day+timedelta(hours=12)]
        self.assertNotIn(day, n.daily(gap))

    def test_albedo_needs_clear_days_in_both_ranges(self):
        cloudy = [("WFJ", datetime(2014, 3, 1)+timedelta(days=i)) for i in range(10)]
        best = n.rank(n.daily(ratios(cloudy)))["ALBEDO"][2014]
        self.assertEqual(best[0]["clear_days_min"], 16)
        march = next(x for x in best if x["date"] == "2014-03-09")
        self.assertEqual((march["clear_days_min"], march["clear_days_sum"]), (6, 22))

    def test_transparency_is_relative_to_the_season(self):
        values = {datetime(y, 3, 1, 12)+timedelta(days=d): 800. for y in range(2012, 2018) for d in range(20)}
        values[datetime(2014, 3, 10, 12)] = 200.
        self.assertAlmostEqual(n.transparency(values)[datetime(2014, 3, 10, 12)], .25)

    def test_reference_years_are_the_published_ones_for_every_point(self):
        rows = [(datetime(y, 3, 7, 13), {"ISWR": 800.}) for y in (1996, 2011, 2012, 2017, 2018)]
        self.assertEqual({t.year for t in n.series([], rows)["WFJ"]}, {2012, 2017})
        self.assertEqual({t.hour for t in n.series([], rows)["WFJ"]}, {12})  # UTC+1 to UTC

    def test_unvalidated_or_foreign_readings_do_not_count(self):
        x = {"codi_estacio": "Z3", "codi_variable": "36", "data_lectura": "2014-03-07T12:00:00.000", "valor_lectura": "800"}
        self.assertEqual(n.series([x], []).get("Z3"), None)
        self.assertEqual(n.series([{**x, "codi_estat": "V"}], [])["Z3"], {datetime(2014, 3, 7, 12): 800.})
        with self.assertRaises(ValueError):
            n.series([{**x, "codi_variable": "32"}], [])


if __name__ == "__main__":
    unittest.main()
