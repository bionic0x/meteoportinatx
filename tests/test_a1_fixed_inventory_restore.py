"""Offline fixed-inventory and elapsed-time contract."""
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import a1_fixed_inventory_restore as fixed  # noqa: E402


class FixedInventoryTests(unittest.TestCase):
    def setUp(self):
        self.anchor = datetime.fromisoformat(fixed.ANCHOR["checked_at"])
        self.got = {"manifest_sha256": fixed.ANCHOR["manifest_sha256"],
                    "restored_files": 253, "restored_packages": 5,
                    "pending": 0, "incomplete": [], "source": "gdrive_only",
                    "remote_readback_verified": True, "campaign_receipt": False}

    def test_before_24_hours_no_readback(self):
        def forbidden(*_args):
            self.fail("no Drive read allowed before maturity")
        result = fixed.repeat(None, clock=lambda: self.anchor + timedelta(hours=24, seconds=-1),
                              restore=forbidden)
        self.assertEqual(result["state"], "NOT_MATURE")
        self.assertFalse(result["same_inventory_verified"])

    def test_exact_24_hours_same_digest_only(self):
        def restore(store, digest):
            self.assertEqual(store, "drive")
            self.assertEqual(digest, fixed.ANCHOR["manifest_sha256"])
            return self.got
        result = fixed.repeat("drive", clock=lambda: self.anchor + timedelta(hours=24), restore=restore)
        self.assertEqual(result["state"], "PASS")
        self.assertEqual(result["elapsed_hours"], 24)
        self.assertFalse(result["forensic_state_durable"])
        self.assertFalse(result["campaign_receipt"])

    def test_fail_closed_on_different_inventory_or_source(self):
        for key, value in (("manifest_sha256", "0"*64), ("restored_files", 254),
                           ("restored_packages", 4), ("pending", 1), ("incomplete", ["x"]),
                           ("source", "github"), ("remote_readback_verified", False),
                           ("campaign_receipt", True)):
            with self.subTest(key=key):
                got = {**self.got, key: value}
                with self.assertRaises(ValueError):
                    fixed.repeat(None, clock=lambda: self.anchor + timedelta(hours=25),
                                 restore=lambda *_: got)


if __name__ == "__main__":
    unittest.main()
