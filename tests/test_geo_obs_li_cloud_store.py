"""Offline contract tests for the cloud LI transport (no provider secrets)."""
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),
              str(Path(__file__).resolve().parents[1]/'src')]
import li_cloud_store as cloud
import geo_obs_li_archive as archive
from archive_store import LocalStore, Conflict
from test_geo_obs_li_tick_v2 import synthetic_snapshot


class CloudStore(unittest.TestCase):
    def fixture(self,root):
        folder=root/('capture-'+'c'*32);folder.mkdir()
        snap=synthetic_snapshot(root,archive)
        info=archive.verify(snap)
        with zipfile.ZipFile(snap) as z:
            rep=json.loads(z.read('replay.json'))
        (folder/'snapshot.zip').write_bytes(snap.read_bytes())
        r={k:rep[k] for k in ('query_start','query_end','catalogue_sha256',
            'sequence_native_complete','decoded_cycles','catalogue_cycles','operational','ledger_eligible')}
        r.update(schema='li-hourly-attempt-v1',state='CAPTURE_RESTORED_COMPLETE',
                 snapshot_sha256=info['archive_sha256'],replay_receipt_sha256=rep['receipt_sha256'])
        r['receipt_sha256']=archive.sha(archive.canonical(r))
        (folder/'hourly-receipt.json').write_bytes(archive.canonical(r)+b'\n')
        return folder,r

    def test_roundtrip_idempotent_and_immutable(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);source=base/'source';source.mkdir()
            remote=base/'remote';remote.mkdir();dest=base/'fresh-worker';dest.mkdir()
            folder,r=self.fixture(source)
            first=cloud.publish(LocalStore(remote),folder)
            self.assertEqual(cloud.publish(LocalStore(remote),folder),first)
            self.assertFalse(first['scientific_replay_verified'])
            # New store instance and empty destination emulate a cold runner.
            result=cloud.restore(LocalStore(remote),r['query_start'],r['receipt_sha256'],
                                 dest,first['marker_sha256'])
            self.assertEqual(result['state'],'RESTORED_ARCHIVE_VERIFIED')
            for name in ('snapshot.zip','hourly-receipt.json'):
                self.assertEqual((dest/folder.name/name).read_bytes(),(folder/name).read_bytes())
            with self.assertRaises(ValueError):
                cloud.restore(LocalStore(remote),r['query_start'],r['receipt_sha256'],dest,first['marker_sha256'])
            with self.assertRaises(Conflict):
                LocalStore(remote).put(first['marker'],b'different')

    def test_tampered_remote_bytes_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);source=base/'source';source.mkdir()
            remote=base/'remote';remote.mkdir();dest=base/'dest';dest.mkdir()
            folder,r=self.fixture(source)
            first=cloud.publish(LocalStore(remote),folder)
            (remote/cloud.object_key(r['snapshot_sha256'])).write_bytes(b'changed')
            with self.assertRaises(ValueError):
                cloud.restore(LocalStore(remote),r['query_start'],r['receipt_sha256'],dest,first['marker_sha256'])
            self.assertEqual(list(dest.iterdir()),[])

    def test_interruption_never_commits_marker(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'source';source.mkdir()
            remote=root/'remote';remote.mkdir()
            folder,r=self.fixture(source)
            store=LocalStore(remote);real=store.put
            def fail_receipt(key,data):
                if key==cloud.object_key(cloud.digest((folder/'hourly-receipt.json').read_bytes())):
                    raise OSError('simulated interruption')
                return real(key,data)
            with patch.object(store,'put',side_effect=fail_receipt):
                with self.assertRaises(OSError):cloud.publish(store,folder)
            self.assertIsNone(store.stat(cloud.marker_key(r['query_start'],r['receipt_sha256'])))
            self.assertEqual(cloud.publish(LocalStore(remote),folder)['state'],'ARCHIVE_READBACK_VERIFIED')

    def test_preview_never_constructs_cloud_client(self):
        with patch.object(cloud,'GDriveStore',side_effect=AssertionError('network not allowed')),patch.object(
                sys,'argv',['li_cloud_store','--backend','gdrive','publish','unused']):
            self.assertEqual(cloud.main(),0)

if __name__=='__main__':unittest.main()
