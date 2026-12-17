import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from alp_intelligence import availability, connectivity, economics


def graph():
    source = {"class": "A", "url": "https://example.invalid/operator",
              "observed_at": "2026-12-17T08:00:00+01:00"}
    return {
        "nodes": ["base", "summit", "other"],
        "access": {"masella": "base", "molina": "other"},
        "pistes": {"p": {"km": 2}},
        "edges": [
            {"id": "lift", "from": "base", "to": "summit", "kind": "lift",
             "state": "open", "source": source},
            {"id": "p1", "from": "summit", "to": "base", "kind": "piste",
             "piste_id": "p", "state": "open", "source": source},
            {"id": "p2", "from": "summit", "to": "other", "kind": "piste",
             "piste_id": "p", "state": "unknown"},
        ],
    }


class TestAlp(unittest.TestCase):
    def test_unknown_link_and_dedup(self):
        r = connectivity(graph(), "2026-12-17T09:00:00+01:00")
        a = r["access"]["masella"]
        self.assertEqual(a["confirmed"]["km"], 2)
        self.assertEqual(a["possible"]["km"], 2)
        self.assertEqual(a["other_access_confirmed"], [])
        self.assertEqual(a["other_access_possible"], ["molina"])

    def test_stale_not_closed(self):
        r = connectivity(graph(), "2026-12-18T09:00:00+01:00")
        self.assertEqual(r["unknown_edges"], 3)
        self.assertEqual(r["access"]["masella"]["confirmed"]["km"], 0)
        self.assertFalse(r["inventory_complete"])

    def test_closed_link(self):
        g = graph()
        g["edges"][2].update(state="closed", source=g["edges"][0]["source"])
        r = connectivity(g, "2026-12-17T09:00:00+01:00")
        self.assertEqual(r["access"]["masella"]["other_access_possible"], [])

    def test_invalid_graph(self):
        g = graph()
        g["edges"][1]["to"] = "missing"
        with self.assertRaises(ValueError):
            connectivity(g, "2026-12-17T09:00:00+01:00")

    def test_missing_length(self):
        g = graph()
        g["pistes"]["p"]["km"] = None
        r = connectivity(g, "2026-12-17T09:00:00+01:00")
        self.assertIsNone(r["access"]["masella"]["confirmed"]["km"])

    def test_history_missing_not_zero(self):
        s = graph()["edges"][0]["source"]
        rows = [{"date": "2026-12-17", "km_open": 50, "source": s},
                {"date": "2026-12-18", "km_open": 0, "source": s}]
        r = availability(rows, "2026-12-17", "2026-12-19", 100)
        self.assertEqual(r["missing_days"], 1)
        self.assertEqual(r["open_days_observed"], 1)
        self.assertEqual(r["days_ge_50pct_observed"], 1)
        self.assertEqual(r["km_days_observed"], 50)
        self.assertEqual(r["km_days_upper_bound"], 150)
        self.assertIsNone(r["season_km_days"])

    def test_unverified_history(self):
        r = availability([{"date": "2026-12-17", "km_open": 50}],
                         "2026-12-17", "2026-12-17", 100)
        self.assertEqual(r["observed_days"], 0)

    def test_economics_ceil(self):
        r = economics(days=13, day_eur=56, pass_eur=730)
        self.assertEqual(r["break_even_days"], 14)
        self.assertEqual(r["pass_savings_eur"], -2)

    def test_economics_invalid(self):
        with self.assertRaises(ValueError):
            economics(days=0, day_eur=56, pass_eur=730)
        with self.assertRaises(ValueError):
            economics(days=3, day_eur=float("nan"), pass_eur=730)


if __name__ == "__main__":
    unittest.main()
