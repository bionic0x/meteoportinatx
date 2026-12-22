import json
import struct
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import geo_obs_socib_coordinate_support as v


class Support(unittest.TestCase):
    def axes(self,kind):
        start=datetime(2026,12,20,12,tzinfo=timezone.utc)
        epoch=datetime(1968,5,23,tzinfo=timezone.utc) if kind=='wmop' else datetime(1950,1,1,tzinfo=timezone.utc)
        values={}
        for var,n in v.AXES[kind].items():
            if var in ('time','ocean_time'):
                t=(start-epoch).total_seconds()
                values[var]=tuple(t+i*10800 for i in range(n)) if kind=='wmop' else tuple(t/3600+i for i in range(n))
            elif var.startswith('lon'):values[var]=tuple(1+i/(n-1) for i in range(n))
            else:values[var]=tuple(38+i*2/(n-1) for i in range(n))
        return values

    def packet(self,kind,values=None):
        values=values or self.axes(kind)
        header='Dataset {\n'+''.join(f' Float64 {k}[{k} = {len(a)}];\n' for k,a in values.items())+'} '+v.PATHS[kind]+';\nData:\n'
        return header.encode()+b''.join(struct.pack('>II'+str(len(a))+'d',len(a),len(a),*a) for a in values.values())

    def test_exact_axes_and_overlap(self):
        w,s=(v.decode(self.packet(k),k) for k in ('wmop','sapo'))
        r=v.summarize(w,s)
        self.assertEqual(len(r['common_valid_times_utc']),25)
        self.assertEqual(r['common_valid_times_utc'][0],'2026-12-20T12:00:00+00:00')
        self.assertTrue(r['site_in_common_bbox'])
        self.assertFalse(r['common_wet_support_verified'])
        self.assertFalse(r['cmems_common_support_verified'])
        self.assertIsNone(r['provider_attested_initialization_utc'])

    def test_unrequested_fields_and_truncation(self):
        raw=self.packet('sapo')
        for bad in (raw[:-1],raw+b'X',raw.replace(b'Float64 time',b'Float64 field',1),
                    raw.replace(v.PATHS['sapo'].encode(),b'other.nc',1)):
            with self.assertRaises(ValueError):v.decode(bad,'sapo')
        head,_,data=raw.partition(b'\nData:\n')
        with self.assertRaises(ValueError):v.decode(head+b'\nData:\n'+struct.pack('>I',9)+data[4:],'sapo')

    def test_monotonic_and_nonfinite(self):
        vals=self.axes('wmop')
        vals['lat_rho']=(float('nan'),)+vals['lat_rho'][1:]
        with self.assertRaises(ValueError):v.decode(self.packet('wmop',vals),'wmop')
        vals=self.axes('wmop')
        vals['ocean_time']=vals['ocean_time'][::-1]
        with self.assertRaises(ValueError):v.decode(self.packet('wmop',vals),'wmop')

    def test_two_allowlisted_requests_only(self):
        opener=Mock();responses=[]
        for k in v.AXES:
            r=MagicMock()
            r.__enter__.return_value=r
            r.status=200;r.geturl.return_value=v.ROOT+v.PATHS[k]+'.dods?'+','.join(v.AXES[k])
            r.read.return_value=self.packet(k)
            responses.append(r)
        opener.open.side_effect=responses
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'trial'
            with patch.object(v,'source',return_value=v.RECEIPT):
                self.assertEqual(v.probe(Path('fixture'),out,opener),0)
            self.assertEqual(opener.open.call_count,2)
            for k,call in zip(v.AXES,opener.open.call_args_list):
                self.assertEqual(call.args[0].full_url,v.ROOT+v.PATHS[k]+'.dods?'+','.join(v.AXES[k]))
            for r in responses:r.read.assert_called_once_with(v.CAP+1)
            doc=json.loads((out/'receipt.json').read_bytes())
            self.assertEqual(doc['physical_field_access'],'NOT_ATTEMPTED')
            self.assertFalse(doc['operational'])
            digest=doc.pop('sha256_receipt')
            self.assertEqual(digest,v.sha(v.catalogue.canonical(doc)))

    def test_timeout_remains_unknown(self):
        opener=Mock();opener.open.side_effect=TimeoutError()
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(v,'source',return_value=v.RECEIPT):
                self.assertEqual(v.probe(Path('fixture'),Path(tmp)/'trial',opener),2)
        self.assertEqual(opener.open.call_count,2)


if __name__=='__main__':unittest.main()
