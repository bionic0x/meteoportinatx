"""Synthetic chronological replay tests; no real skill claim."""
import copy
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from ledger_a1_shadow_replay import replay

UTC = timezone.utc
FREEZE = "2026-12-15T12:00:00Z"


def iso(t):
    return t.isoformat().replace("+00:00", "Z")


def row(day, hour=12, obs=0.0, down=3.0):
    t = datetime(2026, 12, day, hour, tzinfo=UTC)
    return {"pair_id": f"{day}-{hour}", "model": "ecmwf_ifs025",
            "track": "ALIGNED", "station_id": "test", "variable": "temperature_c",
            "valid_from": iso(t), "valid_to": iso(t+timedelta(hours=1)),
            "run_requested_at": iso(t-timedelta(hours=3)),
            "cutoff_at": iso(t-timedelta(hours=2)), "published_at": iso(t-timedelta(hours=1)),
            "lead_hours": 3.0, "variants": {"raw_provider": 4.0, "provider_downscaled": down},
            "observation": {"value": obs, "qc": "1", "row_sha256": "a"*64,
                            "observed_location": [42.5, 2.0, 1800],
                            "source_acquired_at": iso(t+timedelta(hours=2))}}


def snap(rows, asof):
    return {"kind": "A1_EXPERIMENTAL_MATCH_SNAPSHOT", "as_of": asof,
            "campaign_started": False, "official_ledger_records": 0,
            "counts": {"MATCHED_EXPERIMENTAL": len(rows)}, "pairs": rows}


def training():
    return snap([row(d,h) for d in range(1,11) for h in (12,13,14)], FREEZE)


def evaluation(rows=None):
    return snap([row(16)] if rows is None else rows, "2026-12-20T12:00:00Z")


class ShadowReplay(unittest.TestCase):
    def test_capped_bias_common_sample(self):
        g = replay(training(), evaluation(), FREEZE)["groups"][0]
        self.assertEqual(g["correction_c"], -2)
        self.assertEqual(g["metrics"]["provider_downscaled"]["mae"], 3)
        self.assertEqual(g["metrics"]["shadow"]["mae"], 1)
        self.assertEqual(g["metrics"]["shadow"]["n"], 1)
        self.assertEqual(g["altitude_band"], "1500-2000m")
        self.assertEqual(g["regime"], "UNKNOWN")

    def test_insufficient_training_and_empty(self):
        out = replay(snap([], FREEZE), evaluation(), FREEZE)
        self.assertIsNone(out["groups"][0]["metrics"])
        self.assertEqual(out["status"], "NO_ELIGIBLE_CALIBRATION")
        self.assertEqual(replay(training(), evaluation([]), FREEZE)["groups"], [])

    def test_run_before_freeze_excluded(self):
        out = replay(training(), evaluation([row(15,13), row(16)]), FREEZE)
        self.assertEqual(out["excluded_pre_freeze_runs"], 1)
        self.assertEqual(out["groups"][0]["evaluation_pair_ids"], ["16-12"])

    def test_training_available_before_freeze(self):
        train = training()
        train["pairs"][0]["observation"]["source_acquired_at"] = "2026-12-16T00:00:00Z"
        with self.assertRaises(ValueError):
            replay(train, evaluation(), FREEZE)

    def test_duplicate_window_not_extra_evidence(self):
        train = training()
        r = copy.deepcopy(train["pairs"][0])
        r["pair_id"] = "second-run"
        r["run_requested_at"] = "2026-12-01T10:00:00Z"
        r["lead_hours"] = 2
        train["pairs"].append(r)
        train["counts"]["MATCHED_EXPERIMENTAL"] += 1
        g = replay(train, evaluation(), FREEZE)["groups"][0]
        self.assertEqual(g["training_unique_windows"], 30)

    def test_location_change_and_no_activation(self):
        ev = evaluation()
        ev["pairs"][0]["observation"]["observed_location"][0] += .001
        out = replay(training(), ev, FREEZE)
        self.assertEqual(out["groups"][0]["status"], "LOCATION_NOT_STABLE")
        self.assertFalse(out["operational_weights_changed"])
        self.assertFalse(out["meteorological_skill_verified"])


if __name__ == "__main__":
    unittest.main()
