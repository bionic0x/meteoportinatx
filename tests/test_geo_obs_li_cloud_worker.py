"""Single-writer orchestration tests with no network or credentials."""
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),
              str(Path(__file__).resolve().parents[1]/'src')]
import li_cloud_worker as worker
import li_cloud_queue as q
from archive_store import LocalStore

EPOCH=datetime(2026,12,21,0,tzinfo=timezone.utc)
NOW=EPOCH+timedelta(hours=3,minutes=8)


class WorkerCycle(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        base=Path(self.tmp.name);self.root=base/'private';self.root.mkdir()
        self.store=LocalStore(base/'remote');self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close);q.init(self.db)
        self.anchors=[]

    def tick(self,acquire,clock=lambda:NOW,anchor=(0,None),persist=None):
        return worker.tick(self.db,self.store,self.root,EPOCH,anchor,clock,
                           persist or self.anchors.append,acquire)

    def test_incomplete_latest_blocks_backfill(self):
        acquire=Mock(return_value=None)
        result=self.tick(acquire)
        self.assertEqual(result['state'],'LATEST_INCOMPLETE')
        acquire.assert_called_once()
        self.assertEqual(acquire.call_args.args[2],(EPOCH+timedelta(hours=2)).isoformat())
        self.assertEqual(len(self.anchors),2)
        self.assertEqual(q.load(self.store,self.anchors[-1]),q.rows(self.db))
        self.assertEqual(self.tick(acquire,anchor=self.anchors[-1])['state'],'LATEST_BACKOFF')
        self.assertEqual(acquire.call_count,1)

    def test_independent_anchor_failure_blocks_acquisition(self):
        acquire=Mock()
        with self.assertRaises(OSError):
            self.tick(acquire,persist=Mock(side_effect=OSError('anchor unavailable')))
        acquire.assert_not_called()
        self.assertEqual(q.head(self.store)[0],1)
        with self.assertRaises(ValueError):self.tick(acquire)

    def test_latest_then_one_backfill(self):
        # Proof validation is separately exercised by cloud queue/store tests.
        acquire=Mock(return_value=('a'*64,'b'*64))
        with patch.object(q,'verify_proof',return_value=True):
            result=self.tick(acquire)
        self.assertEqual(result['state'],'CYCLE_COMPLETE')
        self.assertEqual([x['role'] for x in result['attempts']],['LATEST','BACKFILL'])
        self.assertEqual(acquire.call_count,2)
        self.assertEqual(len(self.anchors),3)
        self.assertEqual(q.load(self.store,self.anchors[-1]),q.rows(self.db))

    def test_rollover_requires_replan(self):
        acquire=Mock()
        times=iter([NOW,NOW+timedelta(hours=1)])
        r=self.tick(acquire,clock=lambda:next(times))
        self.assertEqual(r['state'],'REPLAN_REQUIRED')
        acquire.assert_not_called()
        self.assertEqual(len(q.rows(self.db)),4)
        self.assertEqual(q.load(self.store,self.anchors[-1]),q.rows(self.db))

    def test_existing_remote_marker_blocks_download(self):
        start=EPOCH.isoformat()
        self.store.put('li-cloud-v1/hours/2026/12/21/00/existing.json',b'fixture')
        provider=Mock()
        with self.assertRaises(ValueError):
            worker.acquire_one(self.store,self.root,start,NOW,provider)
        provider.assert_not_called()

if __name__=='__main__':unittest.main()
