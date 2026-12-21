import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=all(importlib.util.find_spec(x) is not None for x in ('numpy','h5py','pyproj'))
if HAS_LIBS:
    import li_fci_halo_select as s


@unittest.skipUnless(HAS_LIBS,'scientific libs in dedicated CI')
class Selection(unittest.TestCase):
    def area(self,i):
        return SimpleNamespace(width=200,height=100,crs='native',
                               area_extent=(0,i*100,200,(i+1)*100),
                               pixel_size_x=1,pixel_size_y=1,index=i)

    def test_margin_requests_extra_strip(self):
        names=[str(i) for i in range(5)]
        probe=Mock(side_effect=lambda n:self.area(int(n)))
        def bounds(a,box):
            # ROI from global y=115 to 285, so halo crosses into strips 0 and 3.
            return 50,(a.index+1)*100-285,100,(a.index+1)*100-115
        self.assertEqual(s.select(names,probe,bounds),['0','1','2','3'])
        self.assertLessEqual(probe.call_count,8)

    def test_native_inverted_y_selection(self):
        names=[str(i) for i in range(5)]
        def area(n):
            a=self.area(int(n))
            a.area_extent=(0,(a.index+1)*100,200,a.index*100)
            a.pixel_size_y=-1
            return a
        probe=Mock(side_effect=area)
        def bounds(a,box):
            return 50,115-a.index*100,100,285-a.index*100
        self.assertEqual(s.select(names,probe,bounds),['0','1','2','3'])
        self.assertLessEqual(probe.call_count,8)

    def test_native_inverted_gap_refused(self):
        a,b=self.area(1),self.area(2)
        a.area_extent=(0,200,200,100)
        b.area_extent=(0,301,200,201)
        a.pixel_size_y=b.pixel_size_y=-1
        with self.assertRaises(ValueError):
            s.covered({1:(a,20,110),2:(b,-10,80)})

    def test_exact_native_gap_refused(self):
        a,b=self.area(1),self.area(2)
        b.area_extent=(0,201,200,301)
        with self.assertRaises(ValueError):
            s.covered({1:(a,20,110),2:(b,-10,80)})

    def test_eight_probe_cap(self):
        names=[str(i) for i in range(40)]
        probe=Mock(side_effect=lambda n:self.area(int(n)))
        with self.assertRaises(ValueError):
            s.select(names,probe,lambda a,b:(50,-10000,100,10000))
        self.assertEqual(probe.call_count,8)

    def test_horizontal_margin_refused(self):
        with self.assertRaises(ValueError):
            s.select(['0'],lambda n:self.area(0),lambda a,b:(10,20,100,60))

    def test_grid_identity_refused(self):
        a,b=self.area(1),self.area(2)
        b.crs='foreign'
        with self.assertRaises(ValueError):
            s.covered({1:(a,20,110),2:(b,-10,80)})

    def test_assembled_partial_refused(self):
        import li_fci_halo as h
        with patch.object(h,'extract',return_value={}),patch.object(h,'summarize',return_value={
                'portinatx':{'state':'UNKNOWN_NATIVE_MARGIN'},
                'pirineo':{'state':'NATIVE_HALO_COMPLETE'}}):
            with self.assertRaises(ValueError):
                s.validate_scene(None)


if __name__=='__main__':
    unittest.main()
