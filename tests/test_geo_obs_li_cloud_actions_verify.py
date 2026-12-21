"""Independent replay accepts only fresh acquisitions with matching run provenance."""
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),
              str(Path(__file__).resolve().parents[1]/'src')]
import li_cloud_actions as actions
import li_cloud_actions_verify as verifier
import li_cloud_store as cloud
import li_cloud_queue as queue
from archive_store import LocalStore
from test_geo_obs_li_cloud_actions import FakeCAS
from test_geo_obs_li_cloud_store import CloudStore

START=datetime(2026,12,20,12,tzinfo=timezone.utc)
CREATED=START+timedelta(hours=1,minutes=8)
HEAD='a'*40


class VerifyTick(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        base=Path(tmp.name)
        self.root=base/'verify';self.root.mkdir()
        source=base/'source';source.mkdir()
        folder,r=CloudStore().fixture(source)
        r.update(mode='LIVE_EXPLICIT',acquisition_attempted=True,acquisition_exit_code=0,
                 started_utc=(CREATED+timedelta(seconds=1)).isoformat(),
                 finished_utc=(CREATED+timedelta(seconds=2)).isoformat())
        r.pop('receipt_sha256')
        r['receipt_sha256']=cloud.digest(cloud.archive.canonical(r))
        (folder/'hourly-receipt.json').write_bytes(cloud.archive.canonical(r))
        self.store=LocalStore(base/'remote');self.backend=FakeCAS()
        proof=cloud.publish(self.store,folder)
        journal=actions.Journal(self.backend);journal.update(trial='b'*64)
        db=sqlite3.connect(':memory:')
        try:
            queue.init(db);queue.seed(db,START,START+queue.gap.HOUR,CREATED)
            queue.acknowledge(db,self.store,START.isoformat(),proof['receipt_sha256'],proof['marker_sha256'],self.root)
            anchor=actions.commit(self.store,db,journal)
        finally:db.close()
        self.tick=dict(schema='li-actions-tick-v2',run_id='123',run_attempt='1',commit_sha=HEAD,
            state='CYCLE_COMPLETE',event='schedule',anchor=list(anchor),
            started_utc=CREATED.isoformat(),finished_utc=(CREATED+timedelta(seconds=3)).isoformat(),
            acquired=[dict(start=START.isoformat(),role='LATEST',receipt_sha256=proof['receipt_sha256'],
                           marker_sha256=proof['marker_sha256'])],
            operational=False,ledger_eligible=False,recurring_restore_verified=False)
        self.meta=dict(id=123,run_attempt=1,event='schedule',head_branch='main',head_sha=HEAD,
                       created_at=CREATED.isoformat(),status='in_progress',conclusion=None)
        self.now=CREATED+timedelta(minutes=1)
        self.replay=Mock(return_value=dict(state='STRICT_REPLAY_MATCH',
            archive_sha256=proof['snapshot_sha256'],decoded_cycles=r['decoded_cycles'],
            sequence_native_complete=True))

    def verify(self):
        raw=cloud.archive.canonical(self.tick);h=cloud.digest(raw)
        cloud.put_checked(self.store,f'{cloud.PREFIX}/ticks/123-1-{h}.json',raw,cloud.archive.MAX_META)
        return verifier.verify(self.store,self.backend,self.root,'123','1',h,self.meta,self.replay,self.now)

    def test_strict_latest_candidate(self):
        r=self.verify()
        self.assertTrue(r['captures'][0]['scheduled_candidate'])
        self.assertFalse(r['recurring_restore_verified'])
        self.replay.assert_called_once()

    def test_backfill_and_manual_do_not_count(self):
        self.tick['acquired'][0]['role']='BACKFILL'
        self.assertFalse(self.verify()['captures'][0]['scheduled_candidate'])
        self.tick['acquired'][0]['role']='LATEST'
        self.tick['event']=self.meta['event']='workflow_dispatch'
        self.assertFalse(self.verify()['captures'][0]['scheduled_candidate'])

    def test_no_new_capture_is_not_a_qualified_hour(self):
        self.tick['acquired']=[]
        self.assertEqual(self.verify()['captures'],[])
        self.replay.assert_not_called()

    def test_mismatch_and_duplicate_rejected(self):
        self.tick['commit_sha']='c'*40
        with self.assertRaises(ValueError):self.verify()
        self.tick['commit_sha']=HEAD
        self.tick['acquired']*=2
        with self.assertRaises(ValueError):self.verify()

    def test_preview_no_client(self):
        with patch.object(verifier,'GDriveStore',side_effect=AssertionError('network')),patch.object(
                sys,'argv',['li_cloud_actions_verify']):
            self.assertEqual(verifier.main(),0)


if __name__=='__main__':unittest.main()
