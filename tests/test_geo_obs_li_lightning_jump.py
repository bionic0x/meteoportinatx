import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import li_v3_lightning_jump as v


class Jump(unittest.TestCase):
    def rows(self,counts=(24,26,24,28,26,30,60)):
        start=datetime(2026,12,20,22,tzinfo=timezone.utc)
        rows=[]
        for i,n in enumerate(counts):
            a=start+timedelta(minutes=2*i)
            rows.append(dict(start=a.isoformat(),end=(a+v.STEP).isoformat(),
                cell_id='synthetic-cell',physical_flash_count=n,
                native_support_seconds=120,clear_reported_quality_seconds=120,
                evidence_sha256='a'*64,**{f:True for f in v.REQUIRED_FLAGS}))
        return rows

    def signed(self,report):
        return dict(report,receipt_sha256=v.digest(report))

    def test_reference_jump(self):
        r=v.score_window(self.rows())
        self.assertEqual(r['state'],'JUMP_CANDIDATE')
        self.assertEqual(r['rate_per_minute'],30)
        self.assertEqual(r['change_per_minute_squared'],7.5)
        self.assertGreater(r['sigma_level'],2)
        self.assertFalse(r['operational'])

    def test_nonjump(self):
        r=v.score_window(self.rows((24,26,24,28,26,30,30)))
        self.assertEqual(r['state'],'NO_JUMP_CANDIDATE')

    def test_below_activation(self):
        r=v.score_window(self.rows((0,2,4,2,4,2,20)))
        self.assertEqual(r['state'],'BELOW_ACTIVATION_RATE')

    def test_zero_variance_unknown(self):
        self.assertEqual(v.score_window(self.rows((24,24,24,24,24,24,60)))['state'],
                         'UNKNOWN_ZERO_BASELINE_VARIANCE')

    def test_every_evidence_flag_is_required(self):
        for f in v.REQUIRED_FLAGS:
            rows=self.rows();rows[2][f]=False
            self.assertIsNone(v.score_window(rows)['lightning_jump'])

    def test_native_gap_and_bad_evidence(self):
        for key,val in [('native_support_seconds',119),('clear_reported_quality_seconds',0),
                        ('evidence_sha256','bad')]:
            rows=self.rows();rows[0][key]=val
            self.assertEqual(v.score_window(rows)['state'],'UNKNOWN_EXPOSURE_OR_QUALITY')

    def test_discontinuous_time(self):
        rows=self.rows();rows[-1]['start']=rows[-2]['start'];rows[-1]['end']=rows[-2]['end']
        self.assertEqual(v.score_window(rows)['state'],'UNKNOWN_TIME_SUPPORT')

    def test_cell_identity(self):
        rows=self.rows();rows[-1]['cell_id']='different'
        self.assertEqual(v.score_window(rows)['state'],'UNKNOWN_CELL_TRACK')

    def test_unknown_counts(self):
        for x in (None,True,-1,1.5):
            rows=self.rows();rows[0]['physical_flash_count']=x
            self.assertEqual(v.score_window(rows)['state'],'UNKNOWN_FLASH_COUNT')

    def test_raw_native_source_never_admitted(self):
        r=v.evaluate(self.signed(dict(schema='li-event-time-diagnostic-v1',bins=self.rows())))
        self.assertEqual(r['state'],'UNKNOWN_UNQUALIFIED_SOURCE')
        self.assertIsNone(r['lightning_jump'])

    def test_spinup_and_no_promotion(self):
        r=v.evaluate(self.signed(dict(schema=v.SCHEMA,bins=self.rows())))
        self.assertEqual([x['state'] for x in r['bins'][:6]],['UNKNOWN_SPINUP']*6)
        self.assertEqual(r['candidate_bins'],1)
        self.assertFalse(r['source_evidence_authenticated'])
        self.assertFalse(r['operational'])
        self.assertFalse(r['ledger_eligible'])
        self.assertIsNone(r['lightning_jump'])

    def test_receipt_mismatch(self):
        with self.assertRaises(ValueError):
            v.evaluate(dict(schema=v.SCHEMA,bins=[],receipt_sha256='0'*64))


if __name__=='__main__':unittest.main()
