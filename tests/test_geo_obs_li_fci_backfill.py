import importlib.util
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
HAS_LIBS = all(importlib.util.find_spec(x) is not None for x in ("numpy", "h5py", "pyproj"))
if HAS_LIBS:
    import li_fci_backfill as b

NOW = datetime(2026, 12, 25, 6, 20, tzinfo=timezone.utc)
ROOT = "root"


class FakeDrive:
    """Carpetas de la raíz con los nombres de sus archivos."""

    def __init__(self, **folders):
        self.folders = {k.replace("_", "-"): v for k, v in folders.items()}

    def find(self, parent, name):
        if parent == ROOT:
            return {"id": name, "name": name, "parents": [ROOT], "mimeType": b.v3.FOLDER,
                    "trashed": False} if name in self.folders else None
        return {"id": name} if name in self.folders[parent] else None


def hour(day, h):
    return datetime(2026, 12, day, h, tzinfo=timezone.utc)


@unittest.skipUnless(HAS_LIBS, "optional scientific libraries; run in the workflow before any capture")
class Backfill(unittest.TestCase):
    def test_window_is_closed_recent_and_never_before_activation(self):
        hours = b.candidates(NOW)
        self.assertEqual((hours[0], hours[-1]), (hour(25, 5), b.START))
        self.assertEqual(len(hours), 18)
        self.assertEqual(b.candidates(NOW.replace(minute=4))[0], hour(25, 4))
        self.assertEqual(len(b.candidates(NOW + timedelta(days=30))), b.LOOKBACK)

    def test_key_is_reversible_and_shorter_than_any_run_id(self):
        self.assertEqual(b.key(hour(25, 5)), "2026122505")
        self.assertEqual(b.hour_of("2026122505"), hour(25, 5))
        for bad in ("51570696903", "2026122524", "", "2026-12-25"):
            with self.assertRaises(ValueError):
                b.hour_of(bad)

    def test_only_real_evidence_covers_an_hour(self):
        hours = [hour(25, h) for h in (5, 4, 3, 2, 1, 0)]
        drive = FakeDrive(**{
            "li_fci_joint_11": ["evidence.json"],               # 05: ejecución programada completa
            "li_fci_joint_12": [],                              # 04: falló antes de su recibo
            "li_v3_validation_2026122503": ["trial.json"],      # 03: recuperada entera
            "li_fci_validation_2026122503": ["receipt.json"],
            "li_v3_validation_2026122502": ["trial.json"],      # 02: falta la nube
            "li_v3_validation_2026122501": []})                 # 01: rayos a medias
        runs = {"11": hour(25, 5), "12": hour(25, 4)}
        result = b.plan(drive, ROOT, runs, hours)
        self.assertEqual(result["covered"], 1)
        self.assertEqual(result["pending"], [(hour(25, 4), ["li", "fci"]), (hour(25, 2), ["fci"]),
                                             (hour(25, 1), ["fci"]), (hour(25, 0), ["li", "fci"])])
        self.assertEqual(result["blocked"], ["2026122501"])

    def test_failure_is_isolated_reported_without_message_and_not_retried(self):
        def li(when):
            if when == hour(25, 4):
                raise OSError("https://signed.example/secret")
            return "NATIVE_WRITE_VERIFIED"
        crop = Mock(return_value="FCI_CROP_PERSISTED")
        rows = b.recover([(hour(25, h), ["li", "fci"]) for h in (5, 4, 3)], {"li": li, "fci": crop})
        self.assertEqual([b.failed(r) for r in rows], [False, True, False])
        self.assertEqual(rows[1], {"hour": "2026122504", "li": "FAILED_OSError", "fci": "FCI_CROP_PERSISTED"})
        self.assertEqual(crop.call_count, 3)

    def test_limits_by_count_and_time(self):
        pending = [(hour(24, 12) + i * b.gap.HOUR, ["li"]) for i in range(15)]
        writers = {"li": lambda _: "OK"}
        self.assertEqual(len(b.recover(pending, writers, clock=lambda: 0)), b.LIMIT)
        ticks = iter(range(0, 100000, 1000))
        self.assertEqual(len(b.recover(pending, writers, clock=lambda: next(ticks))), 1)

    def test_run_list_must_be_complete(self):
        session = Mock()
        response = session.get.return_value
        response.status_code = 200
        run = {"id": 7, "created_at": "2026-12-25T06:09:00Z"}
        response.json.return_value = {"total_count": 1, "workflow_runs": [run]}
        self.assertEqual(b.scheduled_runs(session, "t", NOW), {"7": hour(25, 5)})
        self.assertFalse(session.get.call_args.kwargs["allow_redirects"])
        response.json.return_value = {"total_count": 2, "workflow_runs": [run]}
        with self.assertRaises(ValueError):
            b.scheduled_runs(session, "t", NOW)

    def test_reread_rejects_another_hour_or_late_scene(self):
        good = {"source": {"target_utc": hour(25, 6).isoformat(),
                           "sensing_end": (hour(25, 6) - timedelta(seconds=40)).isoformat()}}
        with patch.object(b.native, "restore_native", return_value={"complete_capture_restored": True}) as li, \
                patch.object(b.joint, "fci_read", return_value=good) as crop:
            row = b.reread(None, ROOT, hour(25, 5), None, None)
            self.assertEqual(row, {"hour": "2026122505", "li_complete": True, "fci_delay_s": 40.0})
            self.assertEqual((li.call_args.args[2], li.call_args.args[5]), ("2026122505", hour(25, 5)))
            for change in ({"target_utc": hour(25, 5).isoformat()},
                           {"sensing_end": (hour(25, 6) - timedelta(seconds=601)).isoformat()},
                           {"sensing_end": (hour(25, 6) + timedelta(seconds=1)).isoformat()}):
                crop.return_value = {"source": {**good["source"], **change}}
                with self.assertRaises(ValueError):
                    b.reread(None, ROOT, hour(25, 5), None, None)


if __name__ == "__main__":
    unittest.main()
