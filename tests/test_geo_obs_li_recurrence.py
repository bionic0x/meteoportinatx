import sys
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import li_v3_recurrence as r


class Recurrence(unittest.TestCase):
    def test_empty_is_not_certified(self):
        a=r.gap.utc_hour('2026-12-20T00:00:00+00:00')
        b=a+timedelta(hours=24)
        result=r.evaluate(a,b,b+timedelta(hours=1),[],'workflow','sha')
        self.assertEqual(result['qualified_hours'],0)
        self.assertFalse(result['recurring_restore_verified'])

    def test_backfills_and_manual_runs_do_not_count(self):
        a=r.gap.utc_hour('2026-12-20T00:00:00+00:00')
        b=a+timedelta(hours=24)
        rows=[dict(query_start=a.isoformat(),query_end=(a+r.gap.HOUR).isoformat(),
                   started_utc=(a+r.gap.HOUR).isoformat(),finished_utc=(a+r.gap.HOUR).isoformat(),
                   event='workflow_dispatch',workflow_path='workflow',head_sha='sha',run_attempt=1,
                   run_id='123',conclusion='success',native_complete=True,
                   independent_restore_verified=True,evidence_readback_verified=True,historical=True)]
        result=r.evaluate(a,b,b+timedelta(hours=1),rows,'workflow','sha')
        self.assertEqual(result['qualified_hours'],0)


if __name__=='__main__':
    unittest.main()
