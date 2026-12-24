import hashlib
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cds_native_restore_gate as gate


class NativeRestore(unittest.TestCase):
    def setUp(self):
        self.receipts = [
            {"sha256": hashlib.sha256(str(i).encode()).hexdigest(),
             "grib_messages": 7973 if i < 8 else 7976,
             "bytes": 1095467 if i < 8 else 1095464}
            for i in range(9)
        ]
        self.fingerprint = hashlib.sha256(
            "\n".join(sorted(x["sha256"] for x in self.receipts)).encode()
        ).hexdigest()

    def test_exact_inventory(self):
        with patch.object(gate, "FINGERPRINT", self.fingerprint), patch.object(
            gate.cds, "restore", side_effect=self.receipts
        ) as restore:
            report = gate.audit(object())
        self.assertEqual(restore.call_count, 9)
        self.assertEqual(report["state"], "NATIVE_RESTORE_VERIFIED")
        self.assertFalse(report["recurrence_certified"])
        self.assertFalse(report["operational"])

    def test_missing_block(self):
        with patch.object(gate.cds, "restore", return_value=None):
            with self.assertRaises(ValueError):
                gate.audit(object())

    def test_wrong_fingerprint(self):
        with patch.object(gate.cds, "restore", side_effect=self.receipts):
            with self.assertRaises(ValueError):
                gate.audit(object())

    def test_corruption_propagates(self):
        with patch.object(gate.cds, "restore", side_effect=ValueError("hash")):
            with self.assertRaises(ValueError):
                gate.audit(object())


if __name__ == "__main__":
    unittest.main()
