"""Offline two-stage pilot checks. No provider requests or secrets."""
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import Mock

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),
              str(Path(__file__).resolve().parents[1]/'src')]
import li_cloud_pilot as p
import li_cloud_store as cloud
from archive_store import LocalStore
from test_geo_obs_li_cloud_store import CloudStore

START=datetime(2026,12,20,12,tzinfo=timezone.utc)
NOW=START+timedelta(days=3)


class PilotTests(unittest.TestCase):
    def fixture_acquire(self,root,start,now,execute):
        self.assertEqual(start,START);self.assertEqual(now,NOW);self.assertTrue(execute)
        folder,r=CloudStore().fixture(root)
        r.update(acquisition_attempted=True,acquisition_exit_code=0)
        r.pop('receipt_sha256')
        r['receipt_sha256']=cloud.archive.sha(cloud.archive.canonical(r))
        (folder/'hourly-receipt.json').write_bytes(cloud.archive.canonical(r))
        return r

    def roots(self,base):
        out=[base/name for name in ('capture','remote','verify')]
        for root in out:root.mkdir()
        return out

    def test_two_stage_handoff(self):
        with tempfile.TemporaryDirectory() as d:
            root,remote,restored=self.roots(Path(d))
            hand=p.capture(root,LocalStore(remote),START,NOW,self.fixture_acquire)
            self.assertFalse(hand['operational'])
            def replay(snapshot,expected):
                self.assertEqual(cloud.digest(snapshot.read_bytes()),expected)
                return dict(archive_sha256=expected,sequence_native_complete=True,
                            state='STRICT_REPLAY_MATCH',decoded_cycles=1)
            r=p.verify(restored,LocalStore(remote),hand['start'],hand['receipt_sha256'],
                       hand['marker_sha256'],hand['snapshot_sha256'],replay)
            self.assertEqual(r['state'],'STRICT_REPLAY_MATCH')
            self.assertTrue(r['remote_restore_verified'])
            self.assertFalse(r['recurring_restore_verified'])
            self.assertEqual(len(list((remote/cloud.PREFIX/'pilot-verifications').glob('*.json'))),1)

    def test_age_and_duplicate_block_acquisition(self):
        with tempfile.TemporaryDirectory() as d:
            root,remote,restored=self.roots(Path(d))
            store=LocalStore(remote);never=Mock(side_effect=AssertionError('unexpected acquisition'))
            with self.assertRaises(ValueError):
                p.capture(root,store,START,NOW-timedelta(days=2),never)
            p.capture(root,store,START,NOW,self.fixture_acquire)
            with self.assertRaises(ValueError):p.capture(restored,store,START,NOW,never)
            never.assert_not_called()

    def test_partial_or_failed_acquisition_not_published(self):
        with tempfile.TemporaryDirectory() as d:
            root,remote,_=self.roots(Path(d))
            with self.assertRaises(ValueError):
                p.capture(root,LocalStore(remote),START,NOW,Mock(return_value={'state':'CAPTURE_RESTORED_PARTIAL'}))
            self.assertEqual(list(remote.iterdir()),[])

    def test_wrong_anchor_and_replay_failure(self):
        with tempfile.TemporaryDirectory() as d:
            root,remote,restored=self.roots(Path(d));store=LocalStore(remote)
            hand=p.capture(root,store,START,NOW,self.fixture_acquire)
            replay=Mock(return_value={'state':'FAILED'})
            with self.assertRaises(ValueError):
                p.verify(restored,store,hand['start'],hand['receipt_sha256'],'0'*64,hand['snapshot_sha256'],replay)
            replay.assert_not_called()
            with self.assertRaises(ValueError):
                p.verify(restored,store,hand['start'],hand['receipt_sha256'],hand['marker_sha256'],hand['snapshot_sha256'],replay)
            self.assertFalse((remote/cloud.PREFIX/'pilot-verifications').exists())

if __name__=='__main__':unittest.main()
