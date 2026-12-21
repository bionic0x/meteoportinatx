import json
import tempfile
import unittest
from pathlib import Path
import sys
import importlib.util

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
HAS_SATELLITE_LIBS = all(importlib.util.find_spec(x) is not None for x in ["h5py","numpy"])
if HAS_SATELLITE_LIBS:
    import h5py
    import numpy as np
    import geo_obs_atl24_local as a


@unittest.skipUnless(HAS_SATELLITE_LIBS, "optional satellite libraries; required in dedicated satellite CI")
class LocalATL24(unittest.TestCase):
    def make_file(self, path, bad_shape=False):
        with h5py.File(path,"w") as f:
            g=f.create_group("gt1l")
            data={"lat_ph":[39.11,39.11,39.11,40.0,39.11],
                  "lon_ph":[1.51]*5,"class_ph":[40,41,40,40,40],
                  "confidence":[.8,.9,1.1,.8,.9],"delta_time":[10,11,12,13,14],
                  "index_ph":[0,1,2,3,4],"ortho_h":[-10,1,-5,-5,-3],
                  "surface_h":[1]*5,"sigma_thu":[.3]*5,"sigma_tvu":[.2,.2,.2,.2,99999]}
            for k,v in data.items():
                g.create_dataset(k,data=np.array(v[:-1] if bad_shape and k=="confidence" else v))

    def test_candidate_selection(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ATL24_20200124051216_04350606_007_01_003_01.h5"
            self.make_file(p)
            o=Path(d)/"result"
            r=a.run(p,a.sha_file(p),o)
            self.assertEqual(r["candidate_count"],1)
            self.assertEqual(r["state"],"PHOTON_CANDIDATES_ONLY")
            self.assertFalse(r["lat_datum_conversion"])
            self.assertEqual(r["beams"][0]["rejected"],2)
            self.assertEqual(r["beams"][1]["state"],"ABSENT_NOT_ZERO")
            self.assertEqual(json.loads((o/"photons.json").read_text())[0]["instantaneous_depth_candidate_m"],11)
            with self.assertRaises(ValueError):
                a.run(p,"0"*64,Path(d)/"bad")

    def test_misaligned_arrays(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ATL24_20200124051216_04350606_007_01_003_01.h5"
            self.make_file(p,True)
            o=Path(d)/"result"
            self.assertEqual(a.run(p,a.sha_file(p),o)["state"],"UNKNOWN")
            self.assertFalse((o/"photons.json").exists())

    def test_external_link_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ATL24_20200124051216_04350606_007_01_003_01.h5"
            with h5py.File(p,"w") as f:
                f["gt1l"]=h5py.ExternalLink("absent.h5","/gt1l")
            self.assertEqual(a.run(p,a.sha_file(p),Path(d)/"out")["state"],"UNKNOWN")
