import importlib.util
import sys
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=all(importlib.util.find_spec(x) is not None for x in ('numpy','h5py','pyproj'))
if HAS_LIBS:
    import numpy as np
    import li_fci_pair as p
    import li_fci_multicentre as m


class NativeReaderSyntax(unittest.TestCase):
    def test_native_strip_reader_compiles_without_optional_dependencies(self):
        path = Path(__file__).resolve().parents[1] / 'scripts' / 'li_fci_local_reader.py'
        compile(path.read_text(encoding='utf-8'), str(path), 'exec')


@unittest.skipUnless(HAS_LIBS,'scientific libs in dedicated CI')
class Pair(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,21,15,tzinfo=timezone.utc)

    def products(self,minutes):
        result=[]
        for i,k in enumerate(minutes):
            obj=Mock()
            obj.sensing_end=self.now-timedelta(minutes=k)
            obj.__str__=Mock(return_value=str(i))
            result.append(obj)
        coll=Mock()
        coll.search.return_value=result
        return coll,result

    def test_missing_module_label_only(self):
        self.assertEqual(p.module_label(ModuleNotFoundError('private exception',name='pkg_resources')),'pkg_resources')
        self.assertEqual(p.module_label(ModuleNotFoundError('private exception',name='bad/path')),'UNKNOWN')

    def test_latest_consecutive(self):
        coll,rows=self.products([25,15,5])
        self.assertEqual(p.pair_products(coll,self.now),rows[1:])

    def test_gap_refused(self):
        coll,_=self.products([25,5])
        with self.assertRaises(ValueError):
            p.pair_products(coll,self.now)

    def test_duplicate_time_refused(self):
        coll,_=self.products([15,5,5])
        with self.assertRaises(ValueError):
            p.pair_products(coll,self.now)

    def test_catalogue_bound(self):
        coll,_=self.products(list(range(13)))
        with self.assertRaises(ValueError):
            p.pair_products(coll,self.now)

    def test_bidirectional_match_known_shift(self):
        rng=np.random.default_rng(42)
        before=rng.normal(250,4,(75,75))
        before[35,35]=210
        after=np.roll(before,(2,-3),axis=(0,1))-2
        roi=np.zeros(before.shape,dtype=bool)
        roi[35:40,30:35]=True
        r=m.analyze(before,after,roi,600)
        self.assertEqual(r['accepted'],1)
        t=r['tracks'][0]
        self.assertEqual((t['dy_px'],t['dx_px']),(2,-3))
        self.assertAlmostEqual(t['cooling_k_10min'],-2)

    def test_uniform_abstains(self):
        a=np.full((50,50),230.)
        roi=np.zeros(a.shape,dtype=bool)
        roi[25,25]=True
        self.assertEqual(m.analyze(a,a,roi,600)['accepted'],0)

    def test_grid_changed_refused(self):
        a={}
        for k in ('portinatx','pirineo'):
            for f in ('lon','lat','ir','wv','roi'):
                a[k+'_'+f]=np.ones((50,50),dtype=bool if f=='roi' else float)
        b={k:v.copy() for k,v in a.items()}
        b['pirineo_lon'][0,0]+=1
        with self.assertRaises(ValueError):
            m.regions(a,b,600)


if __name__=='__main__':
    unittest.main()
