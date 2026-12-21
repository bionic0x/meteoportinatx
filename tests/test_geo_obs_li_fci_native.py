import hashlib
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=all(importlib.util.find_spec(x) is not None for x in ('numpy','h5py','pyproj'))
if HAS_LIBS:
    import numpy as np
    import li_fci_native as n


@unittest.skipUnless(HAS_LIBS,'scientific libs required in dedicated CI')
class Native(unittest.TestCase):
    def setUp(self):
        self.raw=b'original test bytes'
        self.meta=dict(selected=['entry.nc'],downloaded={'entry.nc':dict(
            bytes=len(self.raw),sha256=hashlib.sha256(self.raw).hexdigest())})

    def test_exact_native_digest(self):
        rows=n.inventory(self.meta)
        self.assertEqual(len(rows),1)
        n.check(self.raw,rows[0])
        with self.assertRaises(ValueError):
            n.check(self.raw+b'x',rows[0])

    def test_duplicate_basename(self):
        self.meta['selected'].append('other/entry.nc')
        self.meta['downloaded']['other/entry.nc']=self.meta['downloaded']['entry.nc']
        with self.assertRaises(ValueError):
            n.inventory(self.meta)

    def test_limit(self):
        self.meta['downloaded']['entry.nc']['bytes']=n.MAX_CHUNK+1
        with self.assertRaises(ValueError):
            n.inventory(self.meta)

    def test_exact_pixels_including_nan(self):
        a={'field':np.array([230.,np.nan])}
        raw=n.crop.encode(a)
        n.exact_arrays(raw,a)
        with self.assertRaises(ValueError):
            n.exact_arrays(raw,{'field':np.array([230.,0.])})

    def test_refuse_existing_and_outside_writes(self):
        drive=n.NativeDrive(Mock(),'root',n.namespace('123'))
        with patch.object(drive,'find',return_value={'id':'existing'}):
            with self.assertRaises(ValueError):
                drive.make_folder('root',drive.folder_name)
        with self.assertRaises(ValueError):
            drive.upload('root','native-000.nc',b'x','application/octet-stream')
        drive.session.request.assert_not_called()


if __name__=='__main__':
    unittest.main()
