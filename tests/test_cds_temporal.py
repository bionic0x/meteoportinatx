import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from datetime import datetime, timezone
from math import fsum
from cds_temporal import cycle_step, increments, precipitation_qc, collect

class Temporal(unittest.TestCase):
    def test_midnight(self):
        self.assertEqual(cycle_step(datetime(2025,9,1,tzinfo=timezone.utc))[1],24)
        self.assertEqual(cycle_step(datetime(2025,9,1,tzinfo=timezone.utc))[0].day,31)
    def test_gap(self):
        self.assertIsNone(increments({24:(1.,0.)})[24])
        self.assertEqual(increments({1:(2.,0.)})[1],(2.,0.))
    def test_signed(self):
        self.assertEqual(increments({1:(-1.,0.),2:(-2.,0.)})[2][0],-1.)
    def test_conservative(self):
        fields={k:(1e-5*k,1e-9) for k in range(1,25)}
        fields[2]=(fields[1][0]-1e-9,1e-9)
        q=precipitation_qc(fields)
        self.assertEqual(q['state'],'QC_SHADOW')
        self.assertTrue(all(v>=0 for v in q['adjusted']))
        self.assertEqual(q['adjusted'][1],0.)
        self.assertAlmostEqual(fsum(q['adjusted']),fields[24][0],places=15)
        self.assertLess(q['raw'][2][0],0.)
    def test_outside_bound(self):
        fields={k:(1e-5*k,1e-12) for k in range(1,25)}
        fields[2]=(0.,1e-12)
        self.assertEqual(precipitation_qc(fields)['state'],'HOLD_NEGATIVE')
    def test_incomplete(self):
        self.assertIsNone(precipitation_qc({24:(.1,0.)})['adjusted'])
    def test_absolute_cap(self):
        fields={k:(1e-5*k,1e-4) for k in range(1,25)}
        fields[2]=(0.,1e-4)
        self.assertEqual(precipitation_qc(fields)['state'],'HOLD_NEGATIVE')
    def test_clean(self):
        self.assertEqual(precipitation_qc({k:(k*1e-6,0.) for k in range(1,25)})['state'],'RAW_NONNEGATIVE')
    def test_duplicate(self):
        t=datetime(2025,9,1,1,tzinfo=timezone.utc)
        r={'valid':t,'param':228,'land':{(39.,1.4):1e-6},'ref':t.replace(hour=0),'end':1,'start':0,'kind':'accum','packing_error':0.}
        with self.assertRaises(ValueError): collect([r,r])
    def test_wrong_cycle(self):
        t=datetime(2025,9,1,1,tzinfo=timezone.utc)
        r={'valid':t,'param':228,'land':{(39.,1.4):1e-6},'ref':t,'end':1,'start':0,'kind':'accum','packing_error':0.}
        with self.assertRaises(ValueError): collect([r])
if __name__=='__main__': unittest.main()
