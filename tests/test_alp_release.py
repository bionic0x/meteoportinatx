import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from alp_release import digest, inspect, restore


def fixture(change=None):
    h='a'*64
    paths=[{'kind':'piste','id':'way/1'}]
    mesh={'schema':'alp-mesh/1','operational_graph_ready':False,
          'source_sha256':{'terrain':h},'nx':2,'ny':2,'step_m':60,
          'elevation_m':[1,2,3,4],'paths':paths}
    m=json.dumps(mesh).encode()
    axis=[str(i) for i in range(240)]
    d={'schema':'alp-dashboard/1','mode':'historical_experimental',
       'official_status':None,'operational_graph_ready':False,'profiles':paths,
       'source_sha256':dict.fromkeys(('terrain','topology','forecast','microclimate'),h),
       'nwp_snapshot':{'schema':'alp-forecast/1','calibrated':False,'hours':240,
                       'source_sha256':{'microclimate':h},'first_hour_utc':axis[0],
                       'last_hour_utc':axis[-1],'generated_at':'2026-12-17T09:00:00Z'}}
    w={'schema':'alp-dynamic/1','calibrated':False,'axis':axis,'domains':{'way/1':'masella'},
       'source_sha256':{'mesh':digest(m),'forecast':h,'micro':h,'topology':h}}
    if change:
        change(d,mesh,w)
    files={'index.html':b'html','alp_3d.js':b'js','alp-data.json':json.dumps(d).encode(),
           'alp-mesh.json':json.dumps(mesh).encode(),'alp-dynamic.json':json.dumps(w).encode()}
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for k,v in files.items():
            z.writestr('site/'+k,v)
    return out.getvalue()


class TestAlpRelease(unittest.TestCase):
    def test_exact_restore(self):
        raw=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'preview.zip'
            src.write_bytes(raw)
            dest=Path(tmp)/'site'
            r=restore(src,digest(raw),dest)
            self.assertEqual(r['vertices'],4)
            self.assertFalse(r['operational_release_ready'])
            self.assertEqual(digest((dest/'index.html').read_bytes()),r['site_sha256']['index.html'])
            with self.assertRaises(FileExistsError):
                restore(src,digest(raw),dest)

    def test_wrong_digest(self):
        with self.assertRaises(ValueError):
            inspect(fixture(),'0'*64)

    def test_wrong_lineage(self):
        raw=fixture(lambda d,m,w:w['source_sha256'].update(forecast='b'*64))
        with self.assertRaises(ValueError):
            inspect(raw,digest(raw))

    def test_reject_operational_claim(self):
        raw=fixture(lambda d,m,w:d.update(operational_graph_ready=True))
        with self.assertRaises(ValueError):
            inspect(raw,digest(raw))

    def test_extra_path(self):
        out=io.BytesIO(fixture())
        with zipfile.ZipFile(out,'a') as z:
            z.writestr('../outside','no')
        raw=out.getvalue()
        with self.assertRaises(ValueError):
            inspect(raw,digest(raw))
