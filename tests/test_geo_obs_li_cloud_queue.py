import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import li_v3_cloud_queue as q
import li_v3_native_persist as n


class Queue(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.db=sqlite3.connect(self.root/'queue.sqlite3')
        self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE hours (start TEXT PRIMARY KEY, complete INTEGER)')
        self.db.execute("INSERT INTO hours VALUES ('2026-12-20T14:00:00+00:00',0)")
        q.init(self.db)
        self.archive=Mock(MAX_META=65536)
        self.archive.canonical.side_effect=lambda x:json.dumps(x,sort_keys=True,separators=(',',':')).encode()
        self.archive.sha.side_effect=lambda b:hashlib.sha256(b).hexdigest()
        self.archive.strict_json.side_effect=json.loads
        self.archive.read_bounded.side_effect=lambda p,c:p.read_bytes()
        self.marker=dict(run_id='123',complete=True,source='capture-'+'a'*32,receipt_sha256='b'*64,snapshot_sha256='c'*64)
        self.r=dict(state='CAPTURE_RESTORED_COMPLETE',sequence_native_complete=True,
                    query_start='2026-12-20T14:00:00+00:00',query_end='2026-12-20T15:00:00+00:00',
                    receipt_sha256='b'*64,snapshot_sha256='c'*64)
        self.replay=dict(state='RESTORED_REPLAY_MATCH',receipt_sha256='d'*64)

    def ack(self,writer=None):
        def write(p,b):
            with p.open('xb') as f:
                f.write(b)
        return q.acknowledge(self.db,'folder',self.marker['run_id'],self.marker,self.r,self.replay,
                             self.archive,self.root,writer or write)

    def test_ack_after_receipt_and_local_unchanged(self):
        self.assertEqual(self.ack(),'ACKNOWLEDGED')
        self.assertEqual(self.db.execute('SELECT complete FROM hours').fetchone()[0],0)
        self.assertEqual(q.summary(self.db,'folder')['verified_cloud_hours'],1)
        self.assertEqual(q.summary(self.db,'folder')['scheduled_hours_certified'],0)
        self.assertEqual(self.ack(),'ALREADY_VERIFIED')
        self.assertEqual(len(list(self.root.glob('*.json'))),1)

    def test_no_ack_when_journal_write_fails(self):
        with self.assertRaises(OSError):
            self.ack(Mock(side_effect=OSError()))
        self.assertEqual(q.summary(self.db,'folder')['verified_cloud_hours'],0)

    def test_incomplete_rejected(self):
        self.marker['complete']=False
        with self.assertRaises(ValueError):
            self.ack()

    def test_conflicting_snapshots_not_counted(self):
        self.ack()
        self.marker.update(run_id='124',snapshot_sha256='e'*64)
        self.r['snapshot_sha256']='e'*64
        self.ack()
        self.assertEqual(q.summary(self.db,'folder')['verified_cloud_hours'],0)
        self.assertEqual(q.summary(self.db,'folder')['conflicting_cloud_hours'],1)

    def test_existing_ack_must_retain_receipt(self):
        self.ack()
        next(self.root.glob('*.json')).unlink()
        with self.assertRaises(OSError):
            self.ack()

    def test_explicit_hour_selected(self):
        hourly=Mock()
        start=n.gap.utc_hour('2026-12-20T14:00:00+00:00')
        hourly.run.return_value=dict(query_start=start.isoformat(),query_end=(start+n.gap.HOUR).isoformat())
        (self.root/('capture-'+'a'*32)).mkdir()
        n.acquire(self.root,hourly,Mock(),Mock(),start)
        self.assertEqual(hourly.run.call_args.kwargs['now'],start+n.gap.HOUR+n.timedelta(minutes=5))


if __name__=='__main__':
    unittest.main()
