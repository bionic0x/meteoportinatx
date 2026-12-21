"""Offline Drive preflight contract tests; no OAuth credentials or network."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),
              str(Path(__file__).resolve().parents[1]/'src')]
import li_cloud_drive_preflight as p
from archive_store import LocalStore
import tempfile


class DrivePreflight(unittest.TestCase):
    def store(self,root,**changes):
        store=LocalStore(root)
        store._ids={'':'fixture-root'}
        store.API='https://invalid.example'
        info=dict(id='fixture-root',mimeType='application/vnd.google-apps.folder',
                  trashed=False,shared=False,capabilities={'canAddChildren':True})
        info.update(changes)
        store._json=Mock(return_value=(200,{},json.dumps(info).encode()))
        store.quota=Mock(return_value={'libre_bytes':p.MIN_FREE+1})
        return store

    def test_preview_no_client(self):
        with patch.object(p,'GDriveStore',side_effect=AssertionError('unexpected client')),patch.object(
                sys,'argv',['li_cloud_drive_preflight']):
            self.assertEqual(p.main(),0)

    def test_read_only_root_and_quota(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);store=self.store(root)
            r=p.run(lambda:store,'fixture-root')
            self.assertEqual(r['state'],'ROOT_QUOTA_VERIFIED')
            self.assertFalse(r['independent_readback_verified'])
            self.assertEqual(list(root.iterdir()),[])

    def test_wrong_root_shared_or_unwritable_fail(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaises(ValueError):p.inspect_root(self.store(root),'other')
            for change in (dict(id='other'),dict(shared=True),dict(trashed=True),
                           dict(capabilities={'canAddChildren':False})):
                with self.assertRaises(ValueError):p.inspect_root(self.store(root,**change),'fixture-root')

    def test_unknown_or_low_quota_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            store=self.store(Path(d))
            for q in (None,{'libre_bytes':None},{'libre_bytes':p.MIN_FREE-1}):
                store.quota.return_value=q
                with self.assertRaises(ValueError):p.inspect_root(store,'fixture-root')

    def test_probe_independent_client(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);first=self.store(root);second=self.store(root)
            factory=Mock(side_effect=[first,second])
            r=p.run(factory,'fixture-root',True)
            self.assertEqual(factory.call_count,2)
            self.assertTrue(r['independent_readback_verified'])
            self.assertFalse(r['operational'])
            self.assertEqual(len(list(root.rglob('*.json'))),1)

    def test_bad_readback_cannot_pass(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);first=self.store(root);second=self.store(root)
            second.get=Mock(return_value=b'wrong')
            with self.assertRaises(ValueError):p.run(Mock(side_effect=[first,second]),'fixture-root',True)

if __name__=='__main__':unittest.main()
