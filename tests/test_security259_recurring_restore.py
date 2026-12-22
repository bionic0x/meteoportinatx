"""Offline contract of seven-slot cold restore; no provider credentials."""
from datetime import date
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import security259_recurring_restore as audit
import security259_archive_restore as restore


class FakeReadOnly:
    def __init__(self, data):
        self.data = data

    def stat(self, key):
        raw = self.data.get(key)
        return None if raw is None else {"size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}

    def get(self, key):
        return self.data[key]


class RecurringRestore(unittest.TestCase):
    def test_partition(self):
        rows = list(restore.load_index().values())
        slots = audit.plan(rows)
        self.assertEqual(len(slots), 7)
        self.assertEqual(sorted(r.artifact for s in slots for r in s),
                         sorted(r.artifact for r in rows))
        self.assertTrue(all(sum(r.size for r in s) <= audit.CAP for s in slots))
        self.assertEqual(slots, audit.plan(reversed(rows)))

    def test_cold_success_and_failure(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("receipt.json", "{}")
        raw = buf.getvalue()
        record = restore.Artifact(123, 456, len(raw), hashlib.sha256(raw).hexdigest())
        store = FakeReadOnly({record.name: raw})
        day = date(2026, 12, 21)
        with tempfile.TemporaryDirectory() as tmp:
            first = audit.audit_store(store, [record], day, tmp)
            second = audit.audit_store(store, [record], day, tmp)
            self.assertEqual(first, second)
            self.assertEqual(first["status"], "SLOT_PASS")
            self.assertFalse(first["recurrence_certified"])
            self.assertFalse(list(Path(tmp).iterdir()))
            store.data[record.name] = b"x"*len(raw)
            self.assertEqual(audit.audit_store(store, [record], day, tmp)["status"], "SLOT_UNKNOWN")
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_metadata_then_changed_bytes(self):
        store = FakeReadOnly({"a": b"original"})
        expected = hashlib.sha256(b"original").hexdigest()
        store.get = lambda key: b"replaced"
        with self.assertRaises(ValueError):
            audit.read_checked(store, "a", 8, expected)


if __name__ == "__main__":
    unittest.main()
