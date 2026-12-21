import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import li_v3_audit as v


class Punctuality(unittest.TestCase):
    def setUp(self):
        self.row=dict(query_start='2026-12-20T13:00:00+00:00',
                      query_end='2026-12-20T14:00:00+00:00')
        self.now=datetime(2026,12,21,tzinfo=timezone.utc)

    def attempt(self, finish='14:12:00', mode='LIVE_EXPLICIT', sha='a'*64,
                state='CAPTURE_RESTORED_COMPLETE', verified=True):
        a=dict(receipt_sha256='b'*64,state=state,archive_verified=verified,snapshot_sha256=sha)
        r=dict(self.row,receipt_sha256='b'*64,snapshot_sha256=sha,mode=mode,
               acquisition_attempted=mode=='LIVE_EXPLICIT',acquisition_exit_code=0,
               started_utc='2026-12-20T14:08:00+00:00',
               finished_utc='2026-12-20T'+finish+'+00:00')
        return a,r

    def classify(self,*records):
        return v.classify(self.row,records,self.now)

    def test_on_time_is_not_scheduled_proof(self):
        r=self.classify(self.attempt())
        self.assertEqual(r['state'],'ON_TIME_LIVE_COMPLETE')
        self.assertFalse(r['scheduled_execution_verified'])
        self.assertFalse(r['remote_restore_verified'])

    def test_late_recovery_preserves_initial_failure(self):
        r=self.classify(self.attempt(state='UNKNOWN',verified=False),
                        self.attempt(finish='16:00:00'))
        self.assertEqual(r['state'],'LATE_LIVE_COMPLETE')
        self.assertEqual(r['attempt_states']['UNKNOWN'],1)
        self.assertEqual(r['first_live_complete_delay_seconds'],7200)

    def test_replay_does_not_count_as_live(self):
        self.assertEqual(self.classify(self.attempt(mode='LOCAL_REPLAY'))['state'],'REPLAY_ONLY_COMPLETE')

    def test_same_bytes_two_receipts_count_as_one_hour(self):
        r=self.classify(self.attempt(),self.attempt(finish='15:00:00'))
        self.assertEqual(r['first_live_complete_delay_seconds'],720)
        self.assertEqual(r['state'],'ON_TIME_LIVE_COMPLETE')

    def test_conflicting_verified_snapshots(self):
        r=self.classify(self.attempt(),self.attempt(sha='c'*64))
        self.assertEqual(r['state'],'UNKNOWN_CONFLICTING_SNAPSHOTS')
        self.assertFalse(r['complete_archive_verified'])

    def test_impossible_chronology(self):
        r=self.classify(self.attempt(finish='14:05:00'))
        self.assertEqual(r['state'],'UNKNOWN_ATTEMPTS')
        self.assertEqual(r['rejected_attempts'],1)

    def test_no_receipt(self):
        self.assertEqual(self.classify()['state'],'MISSING_NO_RECEIPT')

    def test_partial_never_promoted(self):
        r=self.classify(self.attempt(state='CAPTURE_RESTORED_PARTIAL',verified=False))
        self.assertEqual(r['state'],'PARTIAL_REPORTED')
        self.assertFalse(r['complete_archive_verified'])

    def test_probe_get_only(self):
        d=Mock()
        d.request.return_value.json.return_value=dict(id='folder',mimeType=v.v3.FOLDER,
            trashed=False,capabilities=dict(canAddChildren=True,canListChildren=True))
        r=v.probe(d,'folder')
        self.assertTrue(r['oauth_folder_read_verified'])
        self.assertTrue(r['can_add_children_reported'])
        self.assertFalse(r['direct_write_verified'])
        self.assertEqual(d.request.call_count,1)
        self.assertEqual(d.request.call_args.args[0],'GET')

    def test_probe_wrong_folder_rejected(self):
        d=Mock()
        d.request.return_value.json.return_value=dict(id='other',mimeType=v.v3.FOLDER,trashed=False)
        with self.assertRaises(ValueError):
            v.probe(d,'folder')


if __name__=='__main__':
    unittest.main()
