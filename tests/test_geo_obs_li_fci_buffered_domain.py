import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=all(importlib.util.find_spec(x) is not None for x in ('numpy','pyproj'))
if HAS_LIBS:
    import numpy as np
    from pyproj import CRS, Transformer
    import li_fci_buffered_domain as v


@unittest.skipUnless(HAS_LIBS,'optional scientific libraries; required in dedicated CI')
class Buffered(unittest.TestCase):
    def fixture(self):
        c=CRS.from_proj4('+proj=geos +h=35786400 +lon_0=0 +sweep=y +ellps=WGS84 +units=m +no_defs')
        w,s,e,n=v.TRACK
        t=Transformer.from_crs(c.geodetic_crs,c,always_xy=True)
        a,b=t.transform(*np.meshgrid(np.linspace(w,e,33),np.linspace(s,n,33)))
        x=np.arange(np.floor(a.min()/2000)*2000-4000,np.ceil(a.max()/2000)*2000+6000,2000)
        y=np.arange(np.ceil(b.max()/2000)*2000+4000,np.floor(b.min()/2000)*2000-6000,-2000)
        ir=np.full((len(y),len(x)),230.)
        return c,x,y,ir

    def test_core_and_buffer(self):
        c,x,y,ir=self.fixture()
        r=v.from_grid(x,y,c,ir,ir+5)
        self.assertGreater(r['tracking_pixels'],r['core_pixels']*5)
        self.assertFalse((r['core_mask']&~r['tracking_mask']).any())
        self.assertEqual(r['core_paired_available_fraction'],1.)
        self.assertFalse(r['native_pixel_quality_verified'])
        self.assertFalse(r['operational'])

    def test_missing_is_not_valid(self):
        c,x,y,ir=self.fixture()
        r=v.from_grid(x,y,c,ir,ir)
        ir[r['core_mask']]=np.nan
        r=v.from_grid(x,y,c,ir,ir)
        self.assertEqual(r['core_paired_available_fraction'],0.)
        self.assertFalse(r['bt_available'][r['core_mask']].any())

    def test_truncated_buffer(self):
        c,x,y,ir=self.fixture()
        with self.assertRaises(ValueError):
            v.from_grid(x[len(x)//3:],y,c,ir[:,len(x)//3:],ir[:,len(x)//3:])

    def test_wrong_grid_and_channel(self):
        c,x,y,ir=self.fixture()
        with self.assertRaises(ValueError):v.from_grid(x,y,'EPSG:3857',ir,ir)
        with self.assertRaises(ValueError):v.from_grid(x,y,c,ir,ir[:-1])
        x[2]+=100
        with self.assertRaises(ValueError):v.from_grid(x,y,c,ir,ir)

    def test_expanded_selection_preserves_old_core(self):
        self.assertEqual(v.source.BOXES['pirineo'],v.CORE)
        with patch.object(v.source,'select',return_value=['candidate']) as fn:
            self.assertEqual(v.select_entries(['candidate'],None),['candidate'])
            fn.assert_called_once_with(['candidate'],None,v.COVERAGE)


if __name__=='__main__':unittest.main()
