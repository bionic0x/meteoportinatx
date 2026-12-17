"""AX-E5b: measured fields, quality flags and duplicate exclusion."""
import gzip
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo05_ax_observaciones as ao  # noqa: E402


class AxObservations(unittest.TestCase):
    def test_quality_and_duplicates(self):
        times = ao.af.times_axis("2026-11-23", "2026-11-23")
        content = ("NUM_POSTE;AAAAMMJJHH;LAT;LON;ALTI;T;QT;U;QU\n"
                   "09032403;2026112317;42.7;1.8;1997;-6;1;80;1\n"
                   "09032403;2026112318;42.7;1.8;1997;-6;9;80;9\n"
                   "09032403;2026112319;42.7;1.8;1997;-6;2;80;1\n"
                   "09032403;2026112320;42.7;1.8;1997;-6;1;80;1\n"
                   "09032403;2026112320;42.7;1.8;1997;-7;1;80;1\n")
        r, _ = ao.parse(gzip.compress(content.encode()), times)
        self.assertEqual(r["09032403"]["policies"]["validated_only"]["valid_tw_hours"], 1)
        self.assertEqual(r["09032403"]["policies"]["including_filtered_provisional"]["valid_tw_hours"], 2)
        self.assertEqual(r["09032403"]["duplicate_hours"], 1)
        self.assertIsNone(r["09032001"]["point"])

    def test_discovery_separates_raw_and_accepted(self):
        times = ao.af.times_axis("2026-11-23", "2026-11-23")
        content = ("NUM_POSTE;AAAAMMJJHH;LAT;LON;ALTI;T;QT;U;QU\n"
                   "09032403;2026112317;42.7;1.8;1997;-6;1;80;2\n"
                   "09032403;2026112318;42.7;1.8;1997;-6;1;;\n")
        inventory, selected = ao.discover(gzip.compress(content.encode()), times)
        row = inventory["09032403"]
        self.assertEqual(row["finite_raw_RH"], 1)
        self.assertEqual(row["coverage"]["validated_only"]["paired"], 0)
        self.assertEqual(row["QU_counts"], {"2": 1, "missing": 1})
        self.assertEqual(selected, {})

    def test_resource_selection_is_exact(self):
        r = {"title": "HOR_departement_09_periode_2025-2026", "id": "test"}
        self.assertEqual(ao.select_resource({"resources": [r]}), r)
        with self.assertRaises(ValueError):
            ao.select_resource({"resources": [r, r]})

    def test_no_observation_no_score(self):
        self.assertEqual(ao.compare_observations({}, {}, []), {})


if __name__ == "__main__":
    unittest.main()
