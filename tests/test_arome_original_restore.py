import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import arome_original_restore as a


class DriveOnlyRestore(unittest.TestCase):
    def test_missing_stops_without_read(self):
        store=Mock()
        store.stat.return_value=None
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                a.restore(store,Path(d)/"original.zip")
        store.get.assert_not_called()

    def test_restore_and_no_overwrite(self):
        raw=b"fixture"
        sha=hashlib.sha256(raw).hexdigest()
        store=Mock()
        store.stat.return_value={"size":len(raw),"sha256":sha}
        store.get.return_value=raw
        with tempfile.TemporaryDirectory() as d,patch.multiple(a,SIZE=len(raw),SHA=sha),patch.object(a,"verify",return_value={"originals_verified":51}):
            target=Path(d)/"original.zip"
            receipt=a.restore(store,target)
            self.assertEqual(target.read_bytes(),raw)
            self.assertEqual(receipt["source"],"private_drive_only")
            self.assertFalse(receipt["github_fallback"])
            with self.assertRaises(FileExistsError):
                a.restore(store,target)

    def test_streaming_digest_crosses_chunk_boundary(self):
        raw=b"a"*(1024*1024)+b"tail"
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"original.zip"
            target.write_bytes(raw)
            self.assertEqual(a.sha256_file(target),hashlib.sha256(raw).hexdigest())
