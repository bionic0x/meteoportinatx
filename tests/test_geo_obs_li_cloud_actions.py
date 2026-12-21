"""Cold-runner transaction tests. No credentials, real GitHub or Drive requests."""
import copy
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),
              str(Path(__file__).resolve().parents[1]/'src')]
import li_cloud_actions as a
import li_cloud_store as cloud
import li_cloud_queue as q
from archive_store import LocalStore
from test_geo_obs_li_cloud_store import CloudStore

EPOCH=datetime(2026,12,20,12,tzinfo=timezone.utc)
NOW=EPOCH+timedelta(hours=1,minutes=8)
END=EPOCH+timedelta(days=1)


class FakeCAS:
    def __init__(self):
        self.state=copy.deepcopy(a.GENESIS)
    def read(self):
        return cloud.digest(cloud.archive.canonical(self.state)),copy.deepcopy(self.state)
    def cas(self,sha,state):
        if sha!=self.read()[0]:raise ValueError('stale writer')
        a.validate(state)
        self.state=copy.deepcopy(state)


class ActionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        base=Path(self.tmp.name)
        self.root=base/'scratch';self.root.mkdir()
        self.store=LocalStore(base/'remote');self.backend=FakeCAS()

    def fixture_acquire(self,root,start,now,execute):
        folder,r=CloudStore().fixture(root)
        self.assertEqual(start.isoformat(),r['query_start'])
        r.update(acquisition_attempted=True,acquisition_exit_code=0)
        r.pop('receipt_sha256')
        r['receipt_sha256']=cloud.digest(cloud.archive.canonical(r))
        (folder/'hourly-receipt.json').write_bytes(cloud.archive.canonical(r))
        return r

    def run_tick(self,provider,now=NOW):
        return a.run(self.store,self.backend,self.root,EPOCH,END,lambda:now,provider)

    def test_cold_restart_without_reacquisition(self):
        provider=Mock(side_effect=self.fixture_acquire)
        self.assertEqual(self.run_tick(provider),'CYCLE_COMPLETE')
        self.assertEqual(self.backend.state['anchor'][0],2)
        self.assertIsNone(self.backend.state['hour'])
        self.assertIsNone(self.backend.state['checkpoint'])
        self.assertEqual(self.run_tick(provider),'CYCLE_COMPLETE')
        provider.assert_called_once()
        data=q.load(self.store,tuple(self.backend.state['anchor']))
        self.assertEqual(len(data),1)
        self.assertIsNotNone(data[0][3])
        self.assertEqual(len(list((self.store.root/cloud.PREFIX/'attempts').glob('*.json'))),1)

    def test_checkpoint_intent_recovers_before_marker(self):
        put=self.store.put
        def fail(key,raw):
            if key==q.marker_path(1):raise OSError('runner vanished')
            return put(key,raw)
        provider=Mock(return_value={'state':'CAPTURE_RESTORED_PARTIAL'})
        with patch.object(self.store,'put',side_effect=fail):
            with self.assertRaises(OSError):self.run_tick(provider)
        provider.assert_not_called()
        self.assertEqual(q.head(self.store),(0,None))
        self.assertIsNotNone(self.backend.state['checkpoint'])
        self.assertEqual(self.run_tick(provider),'LATEST_INCOMPLETE')
        self.assertEqual(q.head(self.store),tuple(self.backend.state['anchor']))
        provider.assert_called_once()

    def test_orphan_hour_recovers_without_reacquisition(self):
        put=self.store.put
        def fail(key,raw):
            if key.startswith(cloud.PREFIX+'/hours/'):raise OSError('runner vanished')
            return put(key,raw)
        provider=Mock(side_effect=self.fixture_acquire)
        with patch.object(self.store,'put',side_effect=fail):
            with self.assertRaises(OSError):self.run_tick(provider)
        self.assertIsNotNone(self.backend.state['hour'])
        self.assertEqual(self.run_tick(provider),'CYCLE_COMPLETE')
        provider.assert_called_once()
        self.assertIsNone(self.backend.state['hour'])

    def test_checkpoint_commit_before_acknowledgment(self):
        provider=Mock(side_effect=self.fixture_acquire)
        cas=self.backend.cas
        def fail(sha,state):
            if state['anchor'][0]==2 and state['checkpoint'] is None:
                raise OSError('lost runner before CAS')
            return cas(sha,state)
        with patch.object(self.backend,'cas',side_effect=fail):
            with self.assertRaises(OSError):self.run_tick(provider)
        self.assertEqual(q.head(self.store)[0],2)
        self.assertIsNotNone(self.backend.state['checkpoint'])
        self.assertEqual(self.run_tick(provider),'CYCLE_COMPLETE')
        provider.assert_called_once()

    def test_unattested_checkpoint_blocks(self):
        db=sqlite3.connect(':memory:')
        try:
            q.init(db);q.seed(db,EPOCH,EPOCH+q.gap.HOUR,NOW)
            q.checkpoint(self.store,db,(0,None))
        finally:db.close()
        provider=Mock()
        with self.assertRaises(ValueError):self.run_tick(provider)
        provider.assert_not_called()

    def test_stale_cas_and_trial_identity(self):
        j=a.Journal(self.backend);other=a.Journal(self.backend)
        j.update(trial='a'*64)
        with self.assertRaises(ValueError):other.update(trial='b'*64)
        with self.assertRaises(ValueError):self.run_tick(Mock())

    def test_backoff_and_expired_trial(self):
        provider=Mock(return_value={'state':'CAPTURE_RESTORED_PARTIAL'})
        self.assertEqual(self.run_tick(provider),'LATEST_INCOMPLETE')
        self.assertEqual(self.run_tick(provider),'LATEST_BACKOFF')
        with self.assertRaises(ValueError):self.run_tick(provider,END+timedelta(hours=1))
        provider.assert_called_once()

    def test_expired_trial_settles_hour_intent_without_acquisition(self):
        put=self.store.put
        provider=Mock(side_effect=self.fixture_acquire)
        def fail(key,raw):
            if key.startswith(cloud.PREFIX+'/hours/'):raise OSError('runner vanished')
            return put(key,raw)
        with patch.object(self.store,'put',side_effect=fail):
            with self.assertRaises(OSError):self.run_tick(provider)
        with self.assertRaises(ValueError):self.run_tick(provider,END+timedelta(days=1))
        self.assertIsNotNone(self.backend.state['hour'])
        with patch.object(a.acquisition,'run',side_effect=AssertionError('acquisition forbidden')):
            report=a.settle_existing(self.store,self.backend,self.root,EPOCH,END)
            self.assertEqual(report['state'],'EXISTING_INTENTS_SETTLED')
            self.assertEqual(report['verified_hours'],1)
            self.assertFalse(report['operational'])
            self.assertIsNone(self.backend.state['hour'])
            self.assertIsNone(self.backend.state['checkpoint'])
            self.assertEqual(self.backend.state['anchor'][0],2)
            before=self.backend.read()
            self.assertEqual(a.settle_existing(self.store,self.backend,self.root,EPOCH,END),report)
            self.assertEqual(self.backend.read(),before)
        provider.assert_called_once()

    def test_recovery_only_never_creates_trial_or_changes_trial_identity(self):
        before=self.backend.read()
        with self.assertRaises(ValueError):
            a.settle_existing(self.store,self.backend,self.root,EPOCH,END)
        self.assertEqual(self.backend.read(),before)
        a.Journal(self.backend).update(trial='a'*64)
        before=self.backend.read()
        with self.assertRaises(ValueError):
            a.settle_existing(self.store,self.backend,self.root,EPOCH,END)
        self.assertEqual(self.backend.read(),before)

    def test_preview_no_network(self):
        with patch.object(a,'GDriveStore',side_effect=AssertionError('network')),patch.object(
                sys,'argv',['li_cloud_actions']):
            self.assertEqual(a.main(),0)


if __name__=='__main__':unittest.main()
