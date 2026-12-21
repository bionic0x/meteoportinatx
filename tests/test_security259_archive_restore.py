import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from scripts import security259_archive_restore as restore


class ArchiveRestore(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.record = restore.Artifact(123, 456, 0, "")
        path = self.root / self.record.name
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("receipt.json", "{}")
        self.raw = path.read_bytes()
        self.record = restore.Artifact(123, 456, len(self.raw), hashlib.sha256(self.raw).hexdigest())
        self.out = self.root / "output.zip"

    def test_pinned_inventory(self):
        rows = restore.load_index()
        self.assertEqual(len(rows), 34)
        self.assertEqual(sum(r.run is not None for r in rows.values()), 23)
        self.assertEqual(sum(r.size for r in rows.values()), 395666211)
        self.assertEqual(rows[17304595845].size, 209887517)

    def test_single_zip(self):
        result = restore.stage(self.record, self.root, self.out)
        self.assertEqual(result["state"], "OFFLINE_RESTORE_PASS")
        self.assertEqual(self.out.read_bytes(), self.raw)

    def test_reject_corrupt_no_output(self):
        (self.root / self.record.name).write_bytes(b"x" * len(self.raw))
        with self.assertRaises(ValueError):
            restore.stage(self.record, self.root, self.out)
        self.assertFalse(self.out.exists())

    def test_no_overwrite(self):
        self.out.write_bytes(b"existing")
        with self.assertRaises(ValueError):
            restore.stage(self.record, self.root, self.out)
        self.assertEqual(self.out.read_bytes(), b"existing")

    def test_checkout_refused(self):
        with self.assertRaises(ValueError):
            restore.stage(self.record, self.root, self.out, checkout=self.root)

    def test_multipart(self):
        folder = self.root / "security-259-456-multipart"
        folder.mkdir()
        entries = []
        offset = 0
        for i in range(7):
            end = (i + 1) * len(self.raw) // 7
            chunk = self.raw[offset:end]
            name = f"{self.record.name}.part{i+1:03d}"
            (folder / (name + ".bin")).write_bytes(chunk)
            entries.append(dict(name=name, offset=offset, bytes=len(chunk),
                                sha256=hashlib.sha256(chunk).hexdigest()))
            offset = end
        manifest = dict(source_artifact_id=456, source_run_id=123,
                        original_name=self.record.name, original_bytes=self.record.size,
                        original_sha256=self.record.sha, parts=entries)
        raw = json.dumps(manifest).encode()
        (folder / "manifest.json").write_bytes(raw)
        with patch.object(restore, "MULTIPART_ID", 456), \
             patch.object(restore, "MANIFEST_SHA", hashlib.sha256(raw).hexdigest()):
            self.assertEqual(restore.stage(self.record, self.root, self.out, multipart=True)["bytes"],
                             len(self.raw))
            self.assertEqual(self.out.read_bytes(), self.raw)
            self.out.unlink()
            (folder / entries[0]["name"]).write_bytes(b"duplicate")
            with self.assertRaises(ValueError):
                restore.stage(self.record, self.root, self.out, multipart=True)
            self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
