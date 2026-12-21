"""Offline durable cloud queue and recovery contract."""
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),
              str(Path(__file__).resolve().parents[1]/'src')]
import li_cloud_queue as q
import li_cloud_store as cloud
from archive_store import LocalStore
from test_geo_obs_li_cloud_store import CloudStore

START=datetime(2026,12,20,12,tzinfo=timezone.utc)
NOW=START+timedelta(days=2)


class QueueTests(unittest.TestCase):
    def fresh(self):
        db=sqlite3.connect(':memory:');self.addCleanup(db.close)
        q.init(db);return db

    def test_checkpoint_cold_restore_and_backoff(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);remote=base/'remote';remote.mkdir()
            store=LocalStore(remote);db=self.fresh()
            q.seed(db,START,START+timedelta(hours=3),NOW)
            q.fail(db,START.isoformat(),NOW)
            anchor=q.checkpoint(store,db,(0,None))
            self.assertEqual(anchor[0],1)
            q.seed(db,START+timedelta(hours=3),START+timedelta(hours=4),NOW)
            second=q.checkpoint(store,db,anchor)
            self.assertEqual(q.head(store),second)
            path=base/'cold.sqlite3'
            result=q.restore_queue(LocalStore(remote),second,path)
            self.assertEqual(result['state'],'QUEUE_RESTORED_UNRECONCILED')
            with sqlite3.connect(path) as restored:
                self.assertEqual(q.rows(restored),q.rows(db))
                due=q.due_hours(restored,NOW,set())
                self.assertEqual(due,[(START+timedelta(hours=3)).isoformat(),(START+timedelta(hours=1)).isoformat()])
                self.assertEqual(restored.execute('SELECT tries,due FROM cloud_hours WHERE start=?',(START.isoformat(),)).fetchone(),(1,NOW.timestamp()+900))
                restored.execute('DELETE FROM cloud_hours WHERE start!=?',(START.isoformat(),));restored.commit()
                self.assertEqual(q.due_hours(restored,NOW,set()),[])
                self.assertEqual(q.due_hours(restored,NOW+timedelta(minutes=16),set()),[START.isoformat()])
            with self.assertRaises(ValueError):q.restore_queue(store,second,path)
            with self.assertRaises(ValueError):q.checkpoint(store,db,anchor)

    def test_corrupt_state_and_wrong_anchor_fail(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);store=LocalStore(base);db=self.fresh()
            q.seed(db,START,START+timedelta(hours=1),NOW)
            anchor=q.checkpoint(store,db,(0,None))
            with self.assertRaises(ValueError):q.load(store,(1,'0'*64))
            marker=cloud.archive.strict_json(store.get(q.marker_path(1)))
            (base/cloud.object_key(marker['state_sha256'])).write_bytes(b'changed')
            with self.assertRaises(ValueError):q.restore_queue(store,anchor,base/'cold.sqlite3')
            self.assertFalse((base/'cold.sqlite3').exists())

    def test_marker_last_and_restart(self):
        with tempfile.TemporaryDirectory() as d:
            store=LocalStore(Path(d));db=self.fresh()
            q.seed(db,START,START+timedelta(hours=1),NOW)
            put=store.put
            def interrupted(key,raw):
                if key==q.marker_path(1):raise OSError('fixture interruption')
                return put(key,raw)
            with patch.object(store,'put',side_effect=interrupted):
                with self.assertRaises(OSError):q.checkpoint(store,db,(0,None))
            self.assertEqual(q.head(store),(0,None))
            self.assertEqual(q.checkpoint(store,db,(0,None))[0],1)

    def test_receipt_reconciliation_after_cold_restore(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);source=base/'source';source.mkdir()
            remote=base/'remote';remote.mkdir();scratch=base/'scratch';scratch.mkdir()
            folder,r=CloudStore().fixture(source)
            store=LocalStore(remote);pub=cloud.publish(store,folder)
            db=self.fresh();start=q.gap.utc_hour(r['query_start'])
            q.seed(db,start,start+q.gap.HOUR,NOW)
            q.acknowledge(db,store,r['query_start'],r['receipt_sha256'],pub['marker_sha256'],scratch)
            anchor=q.checkpoint(store,db,(0,None));path=base/'cold.sqlite3'
            q.restore_queue(store,anchor,path)
            with sqlite3.connect(path) as restored:
                with self.assertRaises(ValueError):q.due_hours(restored,NOW,set())
                verified=q.reconcile(restored,LocalStore(remote),scratch)
                self.assertEqual(verified,{r['query_start']})
                self.assertEqual(q.due_hours(restored,NOW,verified),[])
                (remote/cloud.object_key(r['snapshot_sha256'])).write_bytes(b'corrupted')
                with self.assertRaises(ValueError):q.reconcile(restored,store,scratch)

    def test_checkpoint_gap_or_bad_names_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            store=LocalStore(Path(d));store.put(q.marker_path(2),b'bad')
            with self.assertRaises(ValueError):q.head(store)

if __name__=='__main__':unittest.main()
