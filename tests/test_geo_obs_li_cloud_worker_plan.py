"""Offline worker planning: outages, maturity, backoff and proof gates."""
import sqlite3
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),
              str(Path(__file__).resolve().parents[1]/'src')]
import li_cloud_worker_plan as p
import li_cloud_queue as q

EPOCH=datetime(2026,12,21,0,tzinfo=timezone.utc)
NOW=EPOCH+timedelta(days=3,minutes=8)


class WorkerPlan(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close);q.init(self.db)

    def verify_latest(self,latest):
        self.db.execute('UPDATE cloud_hours SET receipt=?,marker=? WHERE start=?',('a'*64,'b'*64,latest))
        self.db.commit()
        return {latest}

    def test_long_outage_and_idempotent_inventory(self):
        r=p.plan(self.db,EPOCH,NOW,set())
        self.assertEqual(r['discovered'],72)
        self.assertEqual(r['latest'],(NOW-timedelta(hours=1,minutes=8)).isoformat())
        self.assertEqual(r['latest_action'],'ACQUIRE_LATEST')
        self.assertEqual(r['backfill_candidate'],EPOCH.isoformat())
        self.assertEqual(p.plan(self.db,EPOCH,NOW,set())['discovered'],0)
        self.assertIsNone(p.authorize_backfill(self.db,EPOCH,NOW,r,set()))

    def test_latest_verified_before_backfill(self):
        r=p.plan(self.db,EPOCH,NOW,set())
        verified=self.verify_latest(r['latest'])
        self.assertEqual(p.authorize_backfill(self.db,EPOCH,NOW,r,verified),EPOCH.isoformat())
        self.assertIsNone(p.authorize_backfill(self.db,EPOCH,NOW+timedelta(hours=1),r,verified))

    def test_backoff_blocks_historical_work(self):
        r=p.plan(self.db,EPOCH,NOW,set());q.fail(self.db,r['latest'],NOW)
        nxt=p.plan(self.db,EPOCH,NOW,set())
        self.assertEqual(nxt['latest_action'],'WAIT_BACKOFF')
        self.assertIsNone(nxt['backfill_candidate'])

    def test_reconciliation_required_before_mutation(self):
        r=p.plan(self.db,EPOCH,NOW,set());self.verify_latest(r['latest'])
        with self.assertRaises(ValueError):p.plan(self.db,EPOCH,NOW+timedelta(hours=1),set())
        self.assertEqual(len(q.rows(self.db)),72)

    def test_no_future_or_unbounded_windows(self):
        with self.assertRaises(ValueError):p.plan(self.db,EPOCH,EPOCH+timedelta(minutes=4),set())
        with self.assertRaises(ValueError):p.plan(self.db,EPOCH,NOW+timedelta(days=1000),set())
        self.assertEqual(q.rows(self.db),[])
        r=p.plan(self.db,EPOCH,EPOCH+timedelta(hours=2,minutes=4),set())
        self.assertEqual(r['latest'],EPOCH.isoformat())

if __name__=='__main__':unittest.main()
