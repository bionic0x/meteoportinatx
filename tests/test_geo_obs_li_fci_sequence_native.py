from datetime import datetime,timedelta,timezone
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import li_fci_sequence_plan as plan


def ident(end,i):
    start=end-timedelta(seconds=560)
    def stamp(t):
        return t.strftime('%Y%m%d%H%M%S')
    return ('W_XX-EUMETSAT-Darmstadt,IMG+SAT,MTI1+FCI-1C-RRAD-FDHSI-FD--x-x---x_C_EUMT_'
            f'{stamp(end)}_IDPFI_OPE_{stamp(start)}_{stamp(end)}_N__O_{i:04d}_0000')


class Selection(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,1,1,12,tzinfo=timezone.utc)
        self.rows=[]
        self.names=[]
        for i in range(6):
            end=self.now-timedelta(minutes=55-10*i)
            name=ident(end,i)
            row=Mock(sensing_end=end)
            row.__str__=Mock(return_value=name)
            self.rows.append(row)
            self.names.append(name)
        self.collection=Mock()
        self.collection.search.return_value=self.rows[::-1]

    def test_latest_three_and_six(self):
        self.assertEqual(plan.select(self.collection,3,self.now),self.rows[-3:])
        self.assertEqual(plan.select(self.collection,6,self.now),self.rows)

    def test_exact_historical(self):
        self.assertEqual(plan.select(self.collection,3,self.now,self.names[:3]),self.rows[:3])
        self.assertEqual(plan.ids('123',3),['12301','12302','12303'])

    def test_missing_gap_duplicate_and_overflow(self):
        for rows in [self.rows[:-1]+[self.rows[0]],self.rows[:-2],
                     self.rows[:-2]+[self.rows[-1]],self.rows*3]:
            self.collection.search.return_value=rows
            with self.assertRaises(ValueError):
                plan.select(self.collection,6,self.now)

    def test_malformed_requests_no_provider(self):
        for count,names in [(2,None),(7,None),(3,self.names[:2]),(3,self.names[::2])]:
            with self.assertRaises(ValueError):
                plan.select(self.collection,count,self.now,names)
        self.collection.search.assert_not_called()


HAS_LIBS=all(importlib.util.find_spec(m) is not None for m in ('numpy','h5py','pyproj','requests'))
if HAS_LIBS:
    import numpy as np
    from pyproj import CRS,Transformer
    import li_fci_sequence_native as native


@unittest.skipUnless(HAS_LIBS,'scientific libs in dedicated CI')
class Expanded(unittest.TestCase):
    def setUp(self):
        self.crs=CRS.from_proj4('+proj=geos +h=35786400 +a=6378137 +b=6356752.31424518 +lon_0=0 +sweep=y +units=m')
        t=Transformer.from_crs(self.crs.geodetic_crs,self.crs,always_xy=True)
        x,y=t.transform([.4,3.3],[41.5,43.4])
        self.x=np.arange(min(x)-90000,max(x)+90000,2000.)
        self.y=np.arange(min(y)-90000,max(y)+90000,2000.)
        self.ir=np.full((len(self.y),len(self.x)),230.)

    def test_complete_margin_and_hash(self):
        d=native.buffer_receipt(self.x,self.y,self.crs,self.ir,self.ir)
        self.assertGreater(d['tracking_pixels'],d['core_pixels'])
        self.assertEqual(d['halo_pixels'],17)
        self.assertFalse(d['native_quality_verified'])
        self.assertEqual(d,native.buffer_receipt(self.x,self.y,self.crs,self.ir,self.ir))
        self.ir[0,0]+=1
        self.assertNotEqual(d['digests']['ir105_bt_k'],
            native.buffer_receipt(self.x,self.y,self.crs,self.ir,self.ir)['digests']['ir105_bt_k'])

    def test_margin_and_support_rejected(self):
        with self.assertRaises(ValueError):
            native.buffer_receipt(self.x[40:],self.y,self.crs,self.ir[:,40:],self.ir[:,40:])
        self.ir[:]=np.nan
        with self.assertRaises(ValueError):
            native.buffer_receipt(self.x,self.y,self.crs,self.ir,self.ir)

    def test_expanded_selection_uses_full_union(self):
        with patch.object(native.selection,'select') as call,patch.object(native.crop.source,'bounds') as bounds:
            native.select_chunks(['one'],None)
            call.call_args.kwargs['bounds']('area','ignored')
            bounds.assert_called_once_with('area',native.buffered.COVERAGE)


if __name__=='__main__':
    unittest.main()
