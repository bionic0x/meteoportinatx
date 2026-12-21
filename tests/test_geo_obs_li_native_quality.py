import sys
import unittest
from pathlib import Path
import importlib.util
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS = all(importlib.util.find_spec(x) is not None for x in ('h5py','numpy','pyproj'))
if HAS_LIBS:
    import numpy as np
    import li_v3_native_quality as v


@unittest.skipUnless(HAS_LIBS,'optional scientific libraries; required in dedicated CI')
class Truncation(unittest.TestCase):
    def test_both_conventions_are_visible(self):
        r=v.index_hypotheses(np.array([1,3],dtype='u2'),np.array([10,3001,20,3020],dtype='u2'))
        self.assertEqual(r['0']['duration_ge_3000_ms'],2)
        self.assertEqual(r['1']['duration_ge_3000_ms'],0)
        self.assertTrue(r['0']['in_bounds'] and r['1']['in_bounds'])

    def test_index_zero_disallows_one_based(self):
        r=v.index_hypotheses(np.array([0],dtype='u2'),np.array([3001],dtype='u2'))
        self.assertFalse(r['1']['in_bounds'])
        self.assertIsNone(r['1']['duration_ge_3000_ms'])

    def test_last_index_disallows_zero_based(self):
        r=v.index_hypotheses(np.array([2],dtype='u2'),np.array([1,3000],dtype='u2'))
        self.assertFalse(r['0']['in_bounds'])
        self.assertEqual(r['1']['duration_ge_3000_ms'],1)

    def test_empty_is_not_missing(self):
        r=v.index_hypotheses(np.array([],dtype='u2'),np.array([1],dtype='u2'))
        self.assertEqual(r['0']['count'],0)
        self.assertIsNone(r['0']['duration_min_ms'])

    def test_duplicate_rejected(self):
        with self.assertRaises(ValueError):
            v.index_hypotheses(np.array([1,1],dtype='u2'),np.array([1,2],dtype='u2'))

    def test_negative_or_noninteger_schema_rejected(self):
        with self.assertRaises(ValueError):
            v.index_hypotheses(np.array([-1]),np.array([1],dtype='u2'))


if __name__=='__main__':unittest.main()
