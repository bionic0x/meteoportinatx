"""Preserve the exact IFS72 atmospheric capture; fail closed on unknown quota."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_radiation_preserve as p
from archive_store import LocalStore

ID = 17313614425
PIN = (50496607198, 66104329, "a44d6fcf2d1cc75d014d0d7ffe79b78ae4cdc4f8fb3f2c8e21934a4f0cf686f3")


class AtmosphereArchive(unittest.TestCase):
    def test_exact_pin(self):
        self.assertEqual(p.ARTIFACTS[ID], PIN)
        self.assertEqual(p.archive_path(ID, PIN[0], PIN[2]),
                         f"alp/runs/ifs-atmosphere/{PIN[0]}/{ID}-{PIN[2]}.zip")

    def test_quota_and_readback(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("receipt.json", "{}")
        data = buf.getvalue()
        with tempfile.TemporaryDirectory() as d, patch.dict(
            p.ARTIFACTS, {ID: (PIN[0], len(data), hashlib.sha256(data).hexdigest())}
        ):
            store = LocalStore(Path(d) / "archive")
            for quota in (None, {"libre_bytes": len(data)-1}):
                with patch.object(store, "quota", return_value=quota):
                    with self.assertRaises(RuntimeError):
                        p.archive_one(store, ID, download=lambda _: self.fail("unexpected download"))
            with patch.object(store, "quota", return_value={"libre_bytes": len(data)}):
                self.assertTrue(p.archive_one(store, ID, download=lambda _: data)["readback_verified"])
            with patch.object(store, "quota", return_value=None):
                self.assertEqual(p.archive_one(store, ID, download=lambda _: self.fail("unexpected download"))["status"], "verified_existing")
            target = Path(d) / "restored.zip"
            self.assertTrue(p.restore_zip(store, ID, target)["readback_verified"])
            self.assertEqual(target.read_bytes(), data)
