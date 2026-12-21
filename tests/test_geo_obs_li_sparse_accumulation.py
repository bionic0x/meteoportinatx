import importlib.util
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=all(importlib.util.find_spec(x) is not None for x in ('numpy','h5py'))
if HAS_LIBS:
    import li_v3_sparse_accumulation as v


@unittest.skipUnless(HAS_LIBS,'optional scientific libraries; required in dedicated CI')
class Sparse(unittest.TestCase):
    def fixture(self):
        return dict(starts=[100,130,160],offsets=[0,2,2],x=[1,2,1],y=[1,1,1],
                    values=[4,5,7],warnings={k:[0,0,1] for k in v.WARNINGS})

    def test_empty_is_not_coverage(self):
        rows=v.sparse_windows(**self.fixture())
        self.assertEqual([x['contributing_pixels'] for x in rows],[2,0,1])
        self.assertEqual(rows[1]['state'],'EMPTY_SPARSE_RECORDS')
        self.assertIsNone(rows[1]['physical_flash_count'])
        self.assertFalse(rows[1]['local_exposure_verified'])
        self.assertFalse(rows[2]['reported_warnings_clear'])

    def test_pixel_can_recur_across_windows(self):
        self.assertEqual(len(v.sparse_windows(**self.fixture())),3)

    def test_duplicate_pixel_same_window(self):
        f=self.fixture();f['x']=[1,1,1]
        with self.assertRaises(ValueError):v.sparse_windows(**f)

    def test_offset_errors(self):
        for offsets in ([1,2,3],[0,3,2],[0,2,4]):
            f=self.fixture();f['offsets']=offsets
            with self.assertRaises(ValueError):v.sparse_windows(**f)

    def test_grid_bounds(self):
        f=self.fixture();f['x']=[0,2,1]
        with self.assertRaises(ValueError):v.sparse_windows(**f)

    def test_bad_times(self):
        f=self.fixture();f['starts']=[100,100,130]
        with self.assertRaises(ValueError):v.sparse_windows(**f)

    def test_quality_missing_or_invalid(self):
        for flags in ({}, {k:[0,0,255] for k in v.WARNINGS}):
            f=self.fixture();f['warnings']=flags
            with self.assertRaises(ValueError):v.sparse_windows(**f)

    def test_length_mismatch(self):
        f=self.fixture();f['values']=[1]
        with self.assertRaises(ValueError):v.sparse_windows(**f)


if __name__=='__main__':unittest.main()
