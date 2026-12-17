"""Offline checkpoint transport tests; no Google credentials or network."""
import importlib.util
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "ledger_drive_backup", Path(__file__).resolve().parents[1] / "scripts" / "ledger_drive_backup.py"
)
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


class Store:
    def __init__(self):
        self.items = {}

    def quota(self):
        return {"libre_bytes": 5_000_000_000}

    def put(self, path, raw):
        if path in self.items and self.items[path] != raw:
            raise ValueError("conflict")
        self.items[path] = raw
        return "subido"

    def get(self, path):
        return self.items[path]


def ledger_at(root, license_id="CC-BY-4.0"):
    now = datetime(2026, 12, 17, 10, tzinfo=timezone.utc)
    led = backup.fl.Ledger(root, clock=lambda: now)
    payload = {
        "event_id": "test-day", "domain": "portinatx", "site_id": "test",
        "lat": 39.1, "lon": 1.5, "issued_at": "2026-12-17T09:00:00Z",
        "provider_run_at": "2026-12-17T08:00:00Z",
        "valid_from": "2026-12-17T11:00:00Z", "valid_to": "2026-12-17T12:00:00Z",
        "provider": "open-meteo", "model": "test", "family": "nwp",
        "variable": "precipitation_mm", "unit": "mm", "mode": "amount",
        "prediction": 5.0, "source_id": "open-meteo-forecast",
        "source_license": license_id, "baseline": False,
    }
    added = led.add("forecast", payload)
    led.append_journal("OK", [added["id"]])
    return led


class LedgerDriveTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "ledger"
            root.mkdir(mode=0o700)
            original = ledger_at(root)
            store = Store()
            report = backup.push(root, store)
            self.assertTrue(report["restored_identical"])
            self.assertFalse(report["campaign_receipt"])
            dest = Path(tmp) / "restored"
            backup.restore(report["checkpoint_sha256"], dest, store)
            restored = backup.fl.Ledger(dest)
            self.assertEqual(original.verify(), restored.verify())
            self.assertEqual(list(original.records()), list(restored.records()))
            self.assertEqual(original.journal_path.read_bytes(), restored.journal_path.read_bytes())

    def test_unadmitted_license_no_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger_at(root, "PORTUS-PUERTOS-DEL-ESTADO")
            store = Store()
            with self.assertRaises(ValueError):
                backup.push(root, store)
            self.assertEqual(store.items, {})

    def test_symlink_no_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger_at(root)
            (root / "journal" / "link").symlink_to(root / "journal" / "cycles.jsonl")
            store = Store()
            with self.assertRaises(ValueError):
                backup.push(root, store)
            self.assertEqual(store.items, {})

    def test_unknown_or_low_quota_no_upload(self):
        for quota in (None, {"libre_bytes": 100}):
            with self.subTest(quota=quota), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                ledger_at(root)
                store = Store()
                store.quota = lambda: quota
                with self.assertRaises(ValueError):
                    backup.push(root, store)
                self.assertEqual(store.items, {})

    def test_wrong_digest_no_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "ledger"
            root.mkdir(mode=0o700)
            ledger_at(root)
            store = Store()
            report = backup.push(root, store)
            digest = report["checkpoint_sha256"]
            store.items["ledger/checkpoints/" + digest + ".json.gz"] = b"corrupt"
            dest = Path(tmp) / "restored"
            with self.assertRaises(ValueError):
                backup.restore(digest, dest, store)
            self.assertFalse(dest.exists())


if __name__ == "__main__":
    unittest.main()
