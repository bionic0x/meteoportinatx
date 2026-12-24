import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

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
        self.assertEqual(result["pending"], [(hour(25, 4), ["li", "fci"]), (hour(25, 0), ["li", "fci"]),
                                             (hour(25, 2), ["fci"]), (hour(25, 1), ["fci"])])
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

    def test_turns_reach_both_ends_of_the_window(self):
        both = ["li", "fci"]
        for n in (0, 1, 2, 5, 6):
            pending = [(i, both) for i in range(n)] + [("half", ["fci"])]
            order = [p[0] for p in b.in_turn(pending)]
            self.assertEqual(order[:3], [0, n - 1, 1][:n] + ["half"] * (n < 3))
            self.assertEqual(sorted(map(str, order)), sorted(str(p[0]) for p in pending))

    def test_incomplete_provider_answer_writes_nothing_and_stays_pending(self):
        native = b.native
        with patch.dict(sys.modules, {"geo_obs_li_hourly": Mock(), "geo_obs_li_sequence": Mock()}), \
                patch.object(native, "write_native", return_value={"state": "NATIVE_WRITE_VERIFIED"}) as write, \
                patch.object(native, "acquire") as acquire:
            li = b.live_writers(Mock(), Mock(), "root-folder-id", None)["li"]
            acquire.return_value = (Path("x"), {"state": "ACQUISITION_FAILED"})
            row, = b.recover([(hour(25, 5), ["li"])], {"li": li})
            self.assertEqual(row["li"], "FAILED_ValueError")
            write.assert_not_called()
            acquire.return_value = (Path("x"), {"state": "CAPTURE_RESTORED_COMPLETE"})
            self.assertEqual(li(hour(25, 5)), "NATIVE_WRITE_VERIFIED")
            self.assertEqual((acquire.call_args.args[4], write.call_args.args[2]), (hour(25, 5), "2026122505"))

    def test_cloud_crop_targets_the_end_of_the_hour_and_frees_memory(self):
        memory = Mock()
        store = memory.MemoryFileSystem.store
        with patch.dict(sys.modules, {"geo_obs_li_hourly": Mock(), "geo_obs_li_sequence": Mock(), "eumdac": Mock(),
                                      "fsspec.implementations.memory": memory}), \
                patch.object(b.fci.source, "oauth_token"), patch.object(b.fci, "select_product") as select, \
                patch.object(b.fci, "scene_end", return_value=hour(25, 6)), \
                patch.object(b.fci, "acquire", return_value=(b"x", {})) as acquire, \
                patch.object(b.fci, "make_receipt") as receipt, \
                patch.object(b.fci, "persist", return_value={"state": "FCI_CROP_PERSISTED"}):
            crop = b.live_writers(Mock(), Mock(), "root-folder-id", None)["fci"]
            self.assertEqual(crop(hour(25, 5)), "FCI_CROP_PERSISTED")
            self.assertEqual(select.call_args.args[2], hour(25, 6))
            self.assertEqual(receipt.call_args.args[1]["target_utc"], hour(25, 6).isoformat())
            self.assertEqual(receipt.call_args.args[2], "2026122505")
            acquire.side_effect = OSError
            with self.assertRaises(OSError):
                crop(hour(25, 5))
            self.assertEqual(store.clear.call_count, 2)

    def run_write(self, rows, event="schedule"):
        meta = {"event": event, "head_branch": "main", "path": b.joint.WORKFLOW, "run_attempt": 1}
        fakes = {m: Mock() for m in ("requests", "geo_obs_li_archive", "geo_obs_li_restore_check")}
        fakes["requests"].Session = MagicMock()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            out.touch()
            with patch.dict(sys.modules, fakes), patch.dict("os.environ", {"GITHUB_TOKEN": "t", "GITHUB_OUTPUT": str(out)}), \
                    patch.object(sys, "argv", ["x", "write", "--run-id", "7", "--execute"]), \
                    patch.object(b, "archive_root"), patch.object(b, "GDriveStore"), patch.object(b, "live_writers"), \
                    patch.object(b.joint, "run_info", return_value=meta), patch.object(b, "scheduled_runs"), \
                    patch.object(b, "plan", return_value={"covered": 0, "blocked": [], "pending": rows}), \
                    patch.object(b, "recover", return_value=rows) as recover, contextlib.redirect_stdout(io.StringIO()) as log:
                code = b.main()
            return code, out.read_text(), json.loads(log.getvalue()), recover.called

    def test_only_recovered_hours_go_to_readback(self):
        good, bad = {"hour": "2026122505", "li": "OK", "fci": "OK"}, {"hour": "2026122504", "li": "FAILED_OSError"}
        code, out, log, _ = self.run_write([good, bad])
        self.assertEqual((code, out, log["state"]), (0, "hours=2026122505\n", "BACKFILL_DONE"))
        code, out, log, _ = self.run_write([bad])
        self.assertEqual((code, out, log["state"]), (2, "hours=\n", "BACKFILL_FAILED"))
        self.assertEqual(self.run_write([])[0], 0)

    def test_nothing_is_captured_outside_the_scheduled_run(self):
        code, _, log, called = self.run_write([], event="workflow_dispatch")
        self.assertEqual((code, log["state"], called), (2, "UNKNOWN", False))

    def test_run_list_must_be_complete(self):
        session = Mock()
        response = session.get.return_value
        response.status_code = 200
        run = {"id": 7, "created_at": "2026-12-25T06:09:00Z"}
        response.json.return_value = {"total_count": 1, "workflow_runs": [run]}
        self.assertEqual(b.scheduled_runs(session, "t", NOW), {"7": hour(25, 5)})
        self.assertFalse(session.get.call_args.kwargs["allow_redirects"])
        params = session.get.call_args.kwargs["params"]
        self.assertEqual((params["event"], params["branch"]), ("schedule", "main"))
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
            crop.return_value = good
            li.return_value = {"complete_capture_restored": False}
            with self.assertRaises(ValueError):
                b.reread(None, ROOT, hour(25, 5), None, None)


class Workflow(unittest.TestCase):
    """Sin bibliotecas científicas: corre también en la regresión general."""

    def test_provider_credentials_and_order(self):
        path = Path(__file__).resolve().parents[1] / ".github/workflows/geo-obs-joint-hourly-candidate.yml"
        text = path.read_text(encoding="utf-8")
        write, read = text.split("  backfill:\n")[1].split("  backfill-readback:\n")
        self.assertIn("needs: [prepare, independent-readback]", write)
        self.assertIn("!cancelled() && needs.prepare.result == 'success' && github.repository", write)
        self.assertIn("secrets.EUMDAC_PW", write)
        self.assertIn("needs.backfill.outputs.hours != ''", read)
        self.assertNotIn("EUMDAC", read)
        for job in (write, read):
            self.assertIn("vars.GEO_OBS_NATIVE_RECURRENCE == 'activo' && github.run_attempt == 1", job)


if __name__ == "__main__":
    unittest.main()
