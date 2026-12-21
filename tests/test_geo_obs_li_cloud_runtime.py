"""Single-host runtime cold restart, durable anchor and fail-closed tests."""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),
              str(Path(__file__).resolve().parents[1]/'src')]
import li_cloud_runtime as rt
import li_cloud_queue as q
from archive_store import LocalStore

EPOCH=datetime(2026,12,21,0,tzinfo=timezone.utc)
NOW=EPOCH+timedelta(hours=1,minutes=8)


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        base=Path(self.tmp.name)
        self.state=base/'state';self.state.mkdir(mode=0o700)
        self.anchors=base/'anchors';self.anchors.mkdir(mode=0o700)
        self.store=LocalStore(base/'remote')

    def test_independent_anchor_and_cold_restart(self):
        acquire=Mock(return_value=None)
        r=rt.run_cycle(self.store,self.state,self.anchors,EPOCH,lambda:NOW,acquire)
        self.assertEqual(r['state'],'LATEST_INCOMPLETE')
        self.assertEqual(rt.AnchorJournal(self.anchors).history(),r['anchor'])
        self.assertEqual(r['anchor'][0],2)
        r2=rt.run_cycle(self.store,self.state,self.anchors,EPOCH,lambda:NOW,acquire)
        self.assertEqual(r2['state'],'LATEST_BACKOFF')
        self.assertEqual(r2['anchor'],r['anchor'])
        acquire.assert_called_once()

    def test_exclusive_lock_blocks_second_writer(self):
        acquire=Mock()
        with rt.exclusive(self.state):
            with self.assertRaises(BlockingIOError):
                rt.run_cycle(self.store,self.state,self.anchors,EPOCH,lambda:NOW,acquire)
        acquire.assert_not_called()

    def test_corrupt_anchor_stops_cycle(self):
        journal=rt.AnchorJournal(self.anchors);journal.append((1,'a'*64))
        (self.anchors/'00000001.json').write_bytes(b'changed')
        acquire=Mock()
        with self.assertRaises(ValueError):
            rt.run_cycle(self.store,self.state,self.anchors,EPOCH,lambda:NOW,acquire)
        acquire.assert_not_called()

    def test_remote_ahead_without_intent_blocks(self):
        acquire=Mock()
        with patch.object(rt.AnchorJournal,'append',side_effect=OSError('disk error')):
            with self.assertRaises(OSError):
                rt.run_cycle(self.store,self.state,self.anchors,EPOCH,lambda:NOW,acquire)
        self.assertEqual(q.head(self.store)[0],1)
        self.assertEqual(rt.AnchorJournal(self.anchors).history(),(0,None))
        # Simulate lost independent intent; remote listing is not trusted.
        for path in (self.state/'checkpoint-intents').iterdir():path.unlink()
        with self.assertRaises(ValueError):
            rt.run_cycle(self.store,self.state,self.anchors,EPOCH,lambda:NOW,acquire)
        acquire.assert_not_called()

    def test_automatic_recovery_of_independent_intent(self):
        acquire=Mock(return_value=None)
        with patch.object(rt.AnchorJournal,'append',side_effect=OSError('disk error')):
            with self.assertRaises(OSError):
                rt.run_cycle(self.store,self.state,self.anchors,EPOCH,lambda:NOW,acquire)
        acquire.assert_not_called()
        result=rt.run_cycle(self.store,self.state,self.anchors,EPOCH,lambda:NOW,acquire)
        self.assertEqual(result['state'],'LATEST_INCOMPLETE')
        self.assertEqual(result['anchor'][0],2)
        acquire.assert_called_once()

    def test_explicit_recovery_of_one_attested_successor(self):
        acquire=Mock()
        with patch.object(rt.AnchorJournal,'append',side_effect=OSError('disk error')):
            with self.assertRaises(OSError):
                rt.run_cycle(self.store,self.state,self.anchors,EPOCH,lambda:NOW,acquire)
        expected=q.head(self.store)
        with self.assertRaises(ValueError):
            rt.recover_anchor(self.store,self.state,self.anchors,(1,'0'*64))
        self.assertEqual(rt.recover_anchor(self.store,self.state,self.anchors,expected),expected)
        result=rt.run_cycle(self.store,self.state,self.anchors,EPOCH,lambda:NOW,Mock(return_value=None))
        self.assertEqual(result['state'],'LATEST_INCOMPLETE')

    def test_preview_no_network(self):
        with patch.object(rt,'GDriveStore',side_effect=AssertionError('unexpected client')),patch.object(
                sys,'argv',['li_cloud_runtime','--state-root','unused','--anchor-root','unused',
                            '--cutover-utc','2026-12-21T00:00:00Z']):
            self.assertEqual(rt.main(),0)

    def test_anchor_chain_and_permissions(self):
        journal=rt.AnchorJournal(self.anchors)
        journal.append((1,'a'*64));journal.append((2,'b'*64))
        self.assertEqual(journal.history(),(2,'b'*64))
        with self.assertRaises(ValueError):journal.append((2,'c'*64))
        (self.anchors/'00000001.json').unlink()
        with self.assertRaises(ValueError):journal.history()
        self.state.chmod(0o755)
        with self.assertRaises(ValueError):rt.private_dir(self.state)


if __name__=='__main__':unittest.main()
