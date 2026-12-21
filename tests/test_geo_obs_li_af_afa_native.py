import importlib.util
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock
from datetime import timedelta

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=all(importlib.util.find_spec(x) is not None for x in ('numpy','h5py','pyproj'))
if HAS_LIBS:
    import li_v3_af_afa_native as v
    import h5py


@unittest.skipUnless(HAS_LIBS,'optional scientific dependencies; required in dedicated CI')
class Pair(unittest.TestCase):
    def product(self,end,minutes=10):
        p=Mock();p.sensing_start=end-timedelta(minutes=minutes);p.sensing_end=end
        return p

    def collections(self,af,afa):
        a,b=Mock(),Mock();a.search.return_value=af;b.search.return_value=afa
        return {'AF':a,'AFA':b}

    def test_exact_common_window(self):
        a=self.product(v.TARGET);b=self.product(v.TARGET-timedelta(minutes=5))
        c=self.product(v.TARGET-timedelta(minutes=5))
        products,window=v.select_pair(self.collections([a,b],[c]),v.TARGET)
        self.assertIs(products['AF'],b)
        self.assertEqual(window[1],b.sensing_end)

    def test_missing_and_duplicate_window(self):
        p=self.product(v.TARGET)
        for collections in (self.collections([p],[]),self.collections([p,p],[p])):
            with self.assertRaises(ValueError):v.select_pair(collections,v.TARGET)

    def test_future_and_stale(self):
        for t in (v.TARGET+timedelta(seconds=1),v.TARGET-timedelta(minutes=11)):
            p=self.product(t)
            with self.assertRaises(ValueError):v.select_pair(self.collections([p],[p]),v.TARGET)

    def zipped(self,name,data):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:z.writestr(name,data)
        return buf.getvalue()

    def fixture(self,kind):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'synthetic.nc'
            with h5py.File(path,'w') as h:
                h.attrs['type']=kind;h.attrs['source']='LI'
                t=h.create_dataset('accumulation_start_times',data=[100,130])
                t.attrs['units']='seconds since 2000-01-01 00:00:00.0'
                for k,values in [('accumulation_offsets',[0,1]),('x',[1]),('y',[1]),
                    (v.sparse.FIELDS[kind],[4]),*((k,[0,0]) for k in v.sparse.WARNINGS)]:
                    h.create_dataset(k,data=values)
            return self.zipped('synthetic.nc',path.read_bytes())

    def test_synthetic_native_pair_roundtrip(self):
        payloads={k:self.fixture(k) for k in v.COLLECTIONS}
        doc=v.make_receipt(payloads,{'AF':'synthetic-af','AFA':'synthetic-afa'},
                           (v.TARGET-timedelta(minutes=10),v.TARGET),'123')
        v.verify(payloads,doc,'123')
        self.assertTrue(all(x['decoded_members']==1 for x in doc['products'].values()))
        self.assertFalse(doc['local_exposure_verified'])
        self.assertFalse(doc['provider_checksum_verified'])
        self.assertIsNone(doc['physical_flash_density'])
        with self.assertRaises(ValueError):v.verify(payloads,doc,'124')

    def test_decode_failure_preserved_as_unknown(self):
        raw=self.zipped('original.nc',b'unsupported native member')
        r=v.inspect(raw,'AF')
        self.assertTrue(r['crc_verified'])
        self.assertEqual(r['decoded_members'],0)
        self.assertEqual(r['members'][0]['state'],'CANDIDATE_SCHEMA_UNKNOWN')
        self.assertFalse(r['native_schema_certified'])

    def test_no_netcdf_not_accepted(self):
        with self.assertRaises(ValueError):v.inspect(self.zipped('not-native.txt',b'x'),'AF')

    def test_corruption_and_promotion_rejected(self):
        payloads={k:self.fixture(k) for k in v.COLLECTIONS}
        doc=v.make_receipt(payloads,{'AF':'a','AFA':'b'},
                           (v.TARGET-timedelta(minutes=10),v.TARGET),'123')
        corrupt=dict(payloads,AF=b'not a zip')
        with self.assertRaises((ValueError,zipfile.BadZipFile)):v.verify(corrupt,doc,'123')
        doc.pop('receipt_sha256');doc['physical_flash_density']=1
        doc['receipt_sha256']=v.v3.digest(v.trial.canonical(doc))
        with self.assertRaises(ValueError):v.verify(payloads,doc,'123')


if __name__=='__main__':unittest.main()
