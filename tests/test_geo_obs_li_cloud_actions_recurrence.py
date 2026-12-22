"""Final scheduled audit distinguishes true recurrence, missing and late hours."""
import sys
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),
              str(Path(__file__).resolve().parents[1]/'src')]
import li_cloud_actions_recurrence as r
import li_cloud_store as cloud
from test_geo_obs_li_cloud_actions_verify import VerifyTick, START, CREATED, HEAD


class RecurrenceTests(unittest.TestCase):
    def evaluate(self,ids=None,late=False,duplicate=False,rejected=False):
        if ids is None:ids=[str(i+1) for i in range(24)]
        def qualify(store,root,rid,meta,head,history):
            i=int(rid)-1
            if rejected and i==0:raise ValueError('manual')
            if duplicate and i==1:i=0
            return (START+timedelta(hours=i)).isoformat(),'LATE' if late and i==0 else 'ON_TIME'
        return r.evaluate(None,None,ids,START,START+timedelta(days=1),HEAD,
            START+timedelta(days=1,hours=1),lambda rid:{}, {},qualify)

    def test_exact_24(self):
        result=self.evaluate()
        self.assertTrue(result['recurring_restore_verified'])
        self.assertEqual(result['counts'],{'ON_TIME':24})
        self.assertFalse(result['operational'])

    def test_missing_late_duplicate_and_rejected(self):
        for result in (self.evaluate(ids=['1']),self.evaluate(late=True),
                       self.evaluate(duplicate=True),self.evaluate(rejected=True)):
            self.assertFalse(result['recurring_restore_verified'])
        self.assertEqual(self.evaluate(late=True)['counts']['LATE'],1)
        self.assertEqual(self.evaluate(duplicate=True)['counts']['AMBIGUOUS'],1)
        self.assertEqual(self.evaluate(rejected=True)['rejected_runs'],1)

    def test_duplicate_run_ids_rejected(self):
        with self.assertRaises(ValueError):self.evaluate(ids=['1','1'])

    def test_utc_boundaries_reject_naive_offset_and_fractional_hours(self):
        from datetime import timezone
        for start in (START.replace(tzinfo=None),
                      START.astimezone(timezone(timedelta(hours=1))),
                      START+timedelta(minutes=1)):
            with self.subTest(start=start):
                with self.assertRaises((ValueError,TypeError)):
                    r.evaluate(None,None,['1'],start,start+timedelta(days=1),HEAD,
                        START+timedelta(days=2),lambda rid:{}, {})
        with self.assertRaises(ValueError):
            r.evaluate(None,None,['1'],START,START+timedelta(hours=23),HEAD,
                START+timedelta(days=2),lambda rid:{}, {})

    def test_preview_no_client(self):
        with patch.object(r,'GDriveStore',side_effect=AssertionError('network')),patch.object(
                sys,'argv',['li_cloud_actions_recurrence']):
            self.assertEqual(r.main(),0)


class RealFixture(unittest.TestCase):
    def setUp(self):
        self.fixture=VerifyTick()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        f=self.fixture
        f.replay.return_value.update(strict_match=True,original_replay_sha256='d'*64,
            independent_replay_sha256='d'*64,max_absolute_difference_m=0)
        self.final=dict(f.meta,status='completed',conclusion='success',
            tick_started_at=CREATED.isoformat(),
            tick_completed_at=(CREATED+timedelta(seconds=5)).isoformat(),
            verify_started_at=(CREATED+timedelta(seconds=10)).isoformat(),
            verify_completed_at=(CREATED+timedelta(minutes=2)).isoformat(),
            updated_at=(CREATED+timedelta(minutes=3)).isoformat())

    def qualify(self):
        f=self.fixture
        history=r.anchored_history(f.store,f.backend)
        return r.qualify(f.store,f.root,'123',self.final,HEAD,history,f.replay)

    def test_fresh_replay_and_anchor(self):
        self.fixture.verify()
        self.assertEqual(self.qualify(),(START.isoformat(),'ON_TIME'))
        self.assertEqual(self.fixture.replay.call_count,2)

    def test_manual_metadata_and_late(self):
        self.fixture.verify()
        self.final['event']='workflow_dispatch'
        with self.assertRaises(ValueError):self.qualify()
        self.final['event']='schedule'
        self.final['verify_completed_at']=(CREATED+timedelta(minutes=40)).isoformat()
        self.final['updated_at']=(CREATED+timedelta(minutes=41)).isoformat()
        self.assertEqual(self.qualify(),(START.isoformat(),'LATE'))

    def test_missing_or_changed_independent_proof(self):
        with self.assertRaises(ValueError):self.qualify()
        self.fixture.verify()
        f=self.fixture
        folder=f.store.root/cloud.PREFIX/'tick-verifications'
        next(folder.glob('*.json')).write_bytes(b'changed')
        with self.assertRaises(ValueError):self.qualify()

    def test_unanchored_tick_rejected(self):
        self.fixture.verify()
        f=self.fixture
        with self.assertRaises(ValueError):
            r.qualify(f.store,f.root,'123',self.final,HEAD,{},f.replay)

    def test_recovered_or_backfilled_hour_not_qualified(self):
        self.fixture.tick['acquired'][0]['role']='BACKFILL'
        self.fixture.verify()
        with self.assertRaises(ValueError):self.qualify()


if __name__=='__main__':unittest.main()
