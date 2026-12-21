import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import geo_obs_socib_exact_metadata as v


class Metadata(unittest.TestCase):
    def test_dds_and_das_inventory(self):
        r=v.classify(b'Dataset { Float64 time[time = 72]; Float32 hs[time = 72][x = 178]; } sample;', 'dds')
        self.assertEqual(r['variable_or_attribute_names'],['hs','time'])
        self.assertEqual(r['time_reference_terms'],['time'])
        r=v.classify(b'Attributes { time { String units "hours since 2026-12-21"; String calendar "standard"; } }', 'das')
        self.assertEqual(r['time_reference_terms'],['calendar','time','units'])

    def test_reject_nonmetadata_and_incomplete(self):
        for raw in (b'<html/>',b'Dataset {',b'Dataset {\x00}',b'x'*(v.CAP+1)):
            with self.assertRaises((ValueError,UnicodeError)):
                v.classify(raw,'dds')

    def test_four_metadata_requests_only(self):
        paths={'wmop':'wmop-test.nc','sapo':'sapo-test.nc'}
        opener=Mock()
        responses=[]
        for kind in v.SOURCE:
            for suffix in ('dds','das'):
                r=MagicMock()
                r.__enter__.return_value=r
                r.status=200
                r.geturl.return_value=v.ROOT+paths[kind]+'.'+suffix
                r.read.return_value=b'Dataset { Float64 time[time = 1]; } t;' if suffix=='dds' else b'Attributes { time { String units "hours"; } }'
                responses.append(r)
        opener.open.side_effect=responses
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'trial'
            self.assertEqual(v.probe(paths,out,opener),0)
            for r in responses:r.read.assert_called_once_with(v.CAP+1)
            self.assertEqual(opener.open.call_count,4)
            self.assertTrue(all(c.args[0].full_url.endswith(('.dds','.das')) and '?' not in c.args[0].full_url for c in opener.open.call_args_list))
            import json
            r=json.loads((out/'receipt.json').read_bytes())
            self.assertIsNone(r['provider_attested_initialization_utc'])
            self.assertFalse(r['operational'])
            self.assertEqual(r['field_access'],'NOT_ATTEMPTED')
            digest=r.pop('sha256_receipt')
            self.assertEqual(digest,v.sha(v.catalogue.canonical(r)))

    def test_missing_metadata_is_unknown(self):
        opener=Mock()
        opener.open.side_effect=TimeoutError()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(v.probe({'wmop':'test.nc','sapo':'test.nc'},Path(tmp)/'trial',opener),2)
        self.assertEqual(opener.open.call_count,4)


if __name__=='__main__':unittest.main()
