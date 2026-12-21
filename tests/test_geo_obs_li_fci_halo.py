import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=all(importlib.util.find_spec(x) is not None for x in ('numpy','h5py','pyproj'))
if HAS_LIBS:
    import numpy as np
    import li_fci_halo as h


@unittest.skipUnless(HAS_LIBS,'scientific libs in dedicated CI')
class Halo(unittest.TestCase):
    def arrays(self):
        arrays={}
        for region,(w,s,e,n) in h.crop.source.BOXES.items():
            lon,lat=np.meshgrid(np.linspace(w-4*(e-w),e+4*(e-w),81),
                                np.linspace(s-4*(n-s),n+4*(n-s),81))
            roi=(lon>=w)&(lon<=e)&(lat>=s)&(lat<=n)
            for k,a in zip(h.KEYS,(lon,lat,np.full(lon.shape,230.),np.full(lon.shape,235.),roi)):
                arrays[region+'_'+k]=a
        return arrays

    def test_roundtrip(self):
        a=self.arrays()
        b=h.decode(h.crop.encode(a))
        self.assertEqual(h.summarize(a),h.summarize(b))

    def test_partial_domain_preserved(self):
        a=self.arrays()
        for k in h.KEYS:
            del a['portinatx_'+k]
        b=h.decode(h.crop.encode(a))
        s=h.summarize(b)
        self.assertEqual(s['portinatx']['state'],'UNKNOWN_NATIVE_MARGIN')
        self.assertEqual(s['pirineo']['state'],'NATIVE_HALO_COMPLETE')

    def test_missing_field_refused(self):
        a=self.arrays()
        del a['portinatx_ir']
        with self.assertRaises(ValueError):
            h.summarize(a)

    def test_edge_refusal(self):
        a=self.arrays()
        for k in h.KEYS:
            a['pirineo_'+k]=a['pirineo_'+k][35:,:]
        with self.assertRaises(ValueError):
            h.summarize(a)

    def test_false_mask_refused(self):
        a=self.arrays()
        a['pirineo_roi'][0,0]=True
        with self.assertRaises(ValueError):
            h.summarize(a)

    def test_invalid_roi_refused(self):
        a=self.arrays()
        a['pirineo_ir'][a['pirineo_roi']]=np.nan
        with self.assertRaises(ValueError):
            h.summarize(a)


if __name__=='__main__':
    unittest.main()
