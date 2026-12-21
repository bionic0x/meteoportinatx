from pathlib import Path
import sys
import unittest
import importlib.util
import tempfile
import hashlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=all(importlib.util.find_spec(m) is not None for m in ('numpy','h5py'))
if HAS_LIBS:
    import numpy as np
    import h5py
    import li_fci_direct_archive as direct


@unittest.skipUnless(HAS_LIBS,'scientific libs in dedicated CI')
class DirectArchive(unittest.TestCase):
    def test_inverse_planck_and_missing(self):
        raw=np.array([[1000,65535,0,4096]],dtype=np.uint16)
        vals=direct.calibrate(raw,.05,-10,[0,4095],65535,[950.,1.,0.,1.19104297e-5,1.43877494])
        expected=1.43877494*950/np.log1p(1.19104297e-5*950**3/40)
        self.assertAlmostEqual(float(vals[0,0]),expected,places=4)
        self.assertTrue(np.isnan(vals[0,1:]).all())

    def test_invalid_coefficient_and_packing(self):
        raw=np.ones((2,2),dtype=np.uint16)
        for coeff,fill in [([950.,0.,0.,1e-5,1.4],65535),([950.,1.,0.,1e-5,1.4],1)]:
            with self.assertRaises(ValueError):
                direct.calibrate(raw,.05,-10,[0,4095],fill,coeff)

    def test_archive_sha_and_channel_indices(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'native.nc'
            with h5py.File(p,'w') as f:
                for c in direct.CHANNELS:
                    g=f.create_group('data/'+c+'/measured')
                    g['x']=np.array([1,2],dtype='i2')
                    g['y']=np.array([3,4],dtype='i2')
                    d=g.create_dataset('effective_radiance',data=np.full((2,2),1000,dtype='u2'),compression='gzip',shuffle=True)
                    d.attrs.update({'units':'mW.m-2.sr-1.(cm-1)-1','scale_factor':.05,'add_offset':-10.,
                                    'valid_range':[0,4095],'_FillValue':65535})
                    for k,v in zip(('coefficient_wavenumber','coefficient_a','coefficient_b','constant_c1','constant_c2'),(950.,1.,0.,1.19104297e-5,1.43877494)):
                        g['radiance_to_bt_conversion_'+k]=v
                    g['pixel_quality']=np.zeros((2,2),dtype='u1')
            sha=hashlib.sha256(p.read_bytes()).hexdigest()
            d=direct.verified_strip(p,sha)
            self.assertTrue(np.isfinite(d['ir_105']['bt_k']).all())
            self.assertTrue(np.array_equal(d['ir_105']['bt_k'],d['wv_63']['bt_k']))
            with self.assertRaises(ValueError):
                direct.verified_strip(p,'0'*64)
            with h5py.File(p,'r+') as f:
                f['data/wv_63/measured/y'][:]=[4,5]
            with self.assertRaises(ValueError):
                direct.verified_strip(p,hashlib.sha256(p.read_bytes()).hexdigest())


if __name__=='__main__':
    unittest.main()
