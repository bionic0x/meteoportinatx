"""AX-E5a: time/lead separation, missing fields and evidence guards."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo05_ax_forense as af  # noqa: E402


class AxForensic(unittest.TestCase):
    def test_complete_nights(self):
        times = af.times_axis()
        self.assertEqual(len(times), 22 * 24 + 16)
        self.assertTrue(times[0].endswith("17:00:00+00:00"))
        self.assertTrue(times[-1].endswith("08:00:00+00:00"))

    def test_leads_not_mixed(self):
        times = af.times_axis("2026-12-15", "2026-12-15")
        h = {"time": times, "temperature_2m": [-8]*16, "dew_point_2m": [-9]*16,
             "temperature_2m_previous_day1": [5]*16, "dew_point_2m_previous_day1": [4]*16}
        r = af.summarize({"hourly": h}, {"elevation": 1800}, times)
        night = "2026-12-15"
        self.assertTrue(r["retrospective_day0"]["nights"]["-2"][night]["event"])
        self.assertFalse(r["archived_D1"]["nights"]["-2"][night]["event"])
        self.assertIsNone(r["archived_D3"]["nights"]["-2"][night]["event"])

    def test_no_truth_no_skill(self):
        assets = [{"id": "test", "lat": 42.7, "lon": 1.8, "z": 1800}]
        r = af.evaluate(assets, {}, {"records": []})
        self.assertIsNone(r["skill"])
        self.assertIsNone(r["actual_production"])


if __name__ == "__main__":
    unittest.main()
