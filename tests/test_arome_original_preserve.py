import sys
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import arome_original_preserve as a


class OriginalPreservation(unittest.TestCase):
    def test_bad_zip_rejected(self):
        with self.assertRaises(ValueError):
            a.verify(b"not original")

    def test_conflict_prevents_download(self):
        store=Mock()
        store.stat.return_value={"size":1,"sha256":"wrong"}
        downloader=Mock()
        with self.assertRaises(ValueError):
            a.preserve(store,downloader)
        downloader.assert_not_called()

    def test_unknown_quota_prevents_download(self):
        store=Mock()
        store.stat.return_value=None
        store.quota.return_value=None
        downloader=Mock()
        with self.assertRaises(RuntimeError):
            a.preserve(store,downloader)
        downloader.assert_not_called()

    def test_existing_verified_without_download(self):
        store=Mock()
        store.stat.return_value={"size":a.SIZE,"sha256":a.SHA}
        store.get.return_value=b"fixture"
        downloader=Mock()
        with patch.object(a,"verify",return_value={"originals_verified":51}):
            self.assertTrue(a.preserve(store,downloader)["readback_verified"])
        downloader.assert_not_called()
