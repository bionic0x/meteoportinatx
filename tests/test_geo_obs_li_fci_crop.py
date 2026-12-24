import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import importlib.util

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS = all(importlib.util.find_spec(x) is not None for x in ('numpy','h5py','pyproj'))
if HAS_LIBS:
    import numpy as np
    import li_fci_crop as f


@unittest.skipUnless(HAS_LIBS,'optional scientific libraries; required in dedicated CI')
class Crop(unittest.TestCase):
    def setUp(self):
        self.archive=Mock()
        self.archive.canonical.side_effect=lambda d:json.dumps(d,sort_keys=True,separators=(',',':')).encode()
        self.archive.sha.side_effect=lambda b:hashlib.sha256(b).hexdigest()
        self.arrays={}
        for k,b in f.source.BOXES.items():
            self.arrays[k+'_lon']=np.array([(b[0]+b[2])/2])
            self.arrays[k+'_lat']=np.array([(b[1]+b[3])/2])
            self.arrays[k+'_ir']=np.array([230.])
            self.arrays[k+'_wv']=np.array([235.])
        self.raw=f.encode(self.arrays)
        self.meta=dict(product='synthetic',sensing_end='2026-12-21T13:00:00+00:00',
                       selected=['chunk'],downloaded={'chunk':dict(bytes=10,sha256='a'*64)},
                       regions=f.summarize(self.arrays))
        self.doc=f.make_receipt(self.raw,self.meta,'123',self.archive)

    def test_exact_crop_replay(self):
        self.assertEqual(f.verify(self.raw,self.doc,'123',self.archive),self.meta['regions'])
        self.assertFalse(self.doc['native_chunks_preserved'])

    def test_wrong_bytes(self):
        with self.assertRaises(ValueError):
            f.verify(self.raw+b'x',self.doc,'123',self.archive)

    def test_wrong_geography(self):
        self.arrays['pirineo_lon'][0]=100.
        with self.assertRaises(ValueError):
            f.summarize(self.arrays)

    def test_missing_values_not_zero(self):
        self.arrays['pirineo_ir'][0]=np.nan
        with self.assertRaises(ValueError):
            f.summarize(self.arrays)

    def test_no_overwrite(self):
        drive=f.CropDrive(Mock(),'root',f.name('123'))
        with patch.object(drive,'find',return_value={'id':'existing'}):
            with self.assertRaises(ValueError):
                drive.make_folder('root',drive.folder_name)
        drive.session.request.assert_not_called()

    def test_no_outside_write(self):
        drive=f.CropDrive(Mock(),'root',f.name('123'))
        with self.assertRaises(ValueError):
            drive.upload('root','crop.npz',b'x','application/octet-stream')


if __name__=='__main__':
    unittest.main()
