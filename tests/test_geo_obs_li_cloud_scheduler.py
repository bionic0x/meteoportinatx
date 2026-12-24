"""UTC scheduling, bounded trial and process isolation regression."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'scripts'),
              str(Path(__file__).resolve().parents[1]/'src')]
import li_cloud_scheduler as s

EPOCH=datetime(2026,12,22,0,tzinfo=timezone.utc)
END=EPOCH+timedelta(days=1)


class Scheduler(unittest.TestCase):
    def test_only_mature_hour_and_no_duplicate_tick(self):
        first=EPOCH+timedelta(hours=1,minutes=8)
        self.assertFalse(s.eligible(first-timedelta(minutes=1),EPOCH,END,None))
        self.assertTrue(s.eligible(first,EPOCH,END,None))
        self.assertFalse(s.eligible(first+timedelta(minutes=1),EPOCH,END,s.slot(first)))
        self.assertFalse(s.eligible(first+timedelta(minutes=7),EPOCH,END,None))

    def test_trial_exactly_24_hour_slots(self):
        ticks=[EPOCH+timedelta(hours=i,minutes=8) for i in range(26)]
        self.assertEqual(sum(s.eligible(t,EPOCH,END,None) for t in ticks),24)
        self.assertTrue(s.eligible(END+timedelta(minutes=8),EPOCH,END,None))
        self.assertFalse(s.eligible(END+timedelta(hours=1,minutes=8),EPOCH,END,None))

    def test_utc_independent_of_dst(self):
        t=EPOCH+timedelta(hours=1,minutes=8)
        self.assertEqual(s.slot(t),s.slot(t.astimezone(timezone(timedelta(hours=2)))))
        with self.assertRaises(ValueError):s.slot(t.replace(tzinfo=None))

    def test_timeout_terminates_process_group(self):
        child=Mock(pid=123);child.poll.return_value=None
        child.wait.side_effect=[s.subprocess.TimeoutExpired('fixture',1),0,0]
        with patch.object(s.subprocess,'Popen',return_value=child) as popen,patch.object(s.os,'killpg') as kill:
            self.assertEqual(s.launch(['fixture'],{}),124)
        self.assertTrue(popen.call_args.kwargs['start_new_session'])
        self.assertEqual(kill.call_count,2)

    def test_command_no_secrets_in_arguments(self):
        args=s.command(Path('/private/state'),Path('/private/anchor'),EPOCH)
        self.assertIn('--execute',args)
        self.assertIn(EPOCH.isoformat(),args)
        self.assertNotIn('EUMDAC_PW',str(args))

if __name__=='__main__':unittest.main()
