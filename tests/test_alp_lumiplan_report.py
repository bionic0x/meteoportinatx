import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_lumiplan_report as m


class TestLumiplanReport(unittest.TestCase):
    now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)

    def sample(self, text="", stamp="18/12/2026 à 10:45"):
        return ("<h1>BULLETIN MÉTÉO &amp; D'OUVERTURE DU DOMAINE</h1>"
                "<p>Mise à jour le "+stamp+"</p><p>"+text+"</p>").encode()

    def test_explicit_synthetic_values(self):
        r = m.parse(self.sample("Pistes ouvertes : 0/45 Remontées mécaniques ouvertes : 4/23 Kilomètres ouverts : 7,5/55"), self.now)
        self.assertEqual(r["state"], "DIAGNOSTIC_ONLY")
        self.assertEqual(r["report"], {"pistes_open_declared": 0, "lifts_running_declared": 4, "km_open_declared": 7.5})
        self.assertEqual(r["operator_updated_at"], "2026-12-18T10:45:00+01:00")

    def test_old_summer_page_and_unlabeled_counts(self):
        r = m.parse(self.sample("État du domaine 0/0 Pistes et remontées", "10/08/2026 à 20:45"), self.now)
        self.assertEqual(r["reason"], "stale_or_future_update")
        self.assertIsNone(r["report"])
        r = m.parse(self.sample("État du domaine 0/0 45 pistes Ouvert Fermé"), self.now)
        self.assertEqual(r["reason"], "no_explicit_opening_metrics")

    def test_conflicts_and_invalid_totals(self):
        r = m.parse(self.sample("Pistes ouvertes : 4/45 Pistes ouvertes : 5/45 Remontées mécaniques ouvertes : 0/0 Kilomètres ouverts : 60/55"), self.now)
        self.assertIsNone(r["report"])

    def test_missing_and_conflicting_updates(self):
        self.assertEqual(m.parse(b"0/0", self.now)["reason"], "missing_identity")
        r = m.parse(self.sample("Mise à jour le 18/12/2026 à 11:45"), self.now)
        self.assertEqual(r["reason"], "missing_or_conflicting_update")

    def test_future_and_ambiguous_time(self):
        self.assertEqual(m.parse(self.sample(stamp="18/12/2026 à 15:00"), self.now)["reason"], "stale_or_future_update")
        self.assertEqual(m.parse(self.sample(stamp="25/10/2026 à 02:30"), self.now)["reason"], "invalid_update")

    def test_size_cap(self):
        with self.assertRaises(ValueError):
            m.parse(b"x" * (m.MAX_BYTES + 1), self.now)


if __name__ == "__main__":
    unittest.main()
