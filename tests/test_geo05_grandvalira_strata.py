import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from geo05_grandvalira_strata import classify, build, run, SOURCE


def row(ident, z=2200, slope=10, aspect=0, association="ambigua"):
    return dict(osm_id=ident, dem_z=z, dem_pendiente=slope,
                dem_orientacion=aspect, pista_estado=association)


class Strata(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual(classify(2200, 5, 45), (2200, "E"))
        self.assertEqual(classify(2199.9, 4.99, 359), (2000, "FLAT"))
        self.assertEqual(classify(2200, 5, 315), (2200, "N"))
        self.assertEqual(classify(2200, 5, 360), (2200, "N"))
        with self.assertRaises(ValueError):
            classify(float("nan"), 5, 45)

    def test_pilot_tie_and_controlled_subset(self):
        rows = [row("b", 2200), row("a", 2220),
                row("c", 2240, association="asociada_controlada"),
                row("d", 2450, aspect=90)]
        x = build(rows)
        self.assertEqual(x, build(list(reversed(rows))))
        self.assertEqual(x["strata_count"], 2)
        self.assertEqual(x["controlled_strata_count"], 1)
        self.assertEqual(x["strata"][0]["pilot_all"], "a")
        self.assertEqual(x["strata"][0]["pilot_controlled"], "c")
        self.assertIsNone(x["strata"][1]["pilot_controlled"])
        self.assertEqual(build([row("b"), row("a")])["strata"][0]["pilot_all"], "a")

    def test_reject_duplicate_and_unrecognized_association(self):
        for rows in ([row("a"), row("a")], [row("a", association="invented")]):
            with self.assertRaises(ValueError):
                build(rows)

    def test_frozen_inventory(self):
        x = run(SOURCE)
        self.assertEqual((x["candidate_count"], x["strata_count"], x["controlled_strata_count"]), (573,17,11))
        counts = {}
        for s in x["strata"]:
            for name, value in s["association_counts"].items():
                counts[name] = counts.get(name, 0) + value
        self.assertEqual(counts, {"ambigua":495,"asociada_controlada":71,"sin_pista":7})
