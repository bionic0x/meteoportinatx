import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import geo_obs_li_archive as a

NAME = 'W_XX-EUMETSAT-Darmstadt,IMG+SAT,MTI1+LI-2-LFL--FD--x-x--ARC-x_C_EUMT_20261220121021_L2PF_OPE_20261220120003_20261220121003_N__O_0073_0000'


class ArchiveTest(unittest.TestCase):
    def fixture(self, root):
        c, r, f = root/'catalogue.md', root/'replay.json', root/(NAME+'.zip')
        cat, native = b'catalogue synthetic', b'native synthetic'
        c.write_bytes(cat); f.write_bytes(native)
        report = {'catalogue_sha256': a.sha(cat), 'catalogue_cycles': 1, 'decoded_cycles': 1,
                  'sequence_native_complete': True, 'operational': False, 'ledger_eligible': False,
                  'products': [{'product': NAME, 'state': 'NATIVE_DIAGNOSTIC_ONLY', 'sha256': a.sha(native),
                                'md5': hashlib.md5(native).hexdigest(), 'bytes': len(native)}]}
        report['receipt_sha256'] = a.sha(a.canonical(report)); r.write_bytes(a.canonical(report))
        return c, r, f

    def test_roundtrip_deterministic_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); c, r, f = self.fixture(root)
            x, y = root/'x.zip', root/'y.zip'
            first = a.capture(c, r, root, x)
            self.assertEqual(first, a.verify(x)); self.assertEqual(first, a.capture(c, r, root, y))
            with self.assertRaises(FileExistsError): a.capture(c, r, root, x)
            with zipfile.ZipFile(x) as z: self.assertEqual(z.read('native/'+f.name), f.read_bytes())

    def test_native_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); c, r, f = self.fixture(root); f.write_bytes(b'changed')
            with self.assertRaises(ValueError): a.capture(c, r, root, root/'x.zip')
            self.assertFalse((root/'x.zip').exists())

    def test_modified_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); c, r, f = self.fixture(root); x = root/'x.zip'; a.capture(c, r, root, x)
            with zipfile.ZipFile(x) as z: data = {n:z.read(n) for n in z.namelist()}
            data['catalogue.original'] = b'bad'
            with zipfile.ZipFile(x, 'w') as z:
                for n,v in data.items(): z.writestr(n,v)
            with self.assertRaises(ValueError): a.verify(x)

    def test_missing_and_failed_are_not_promoted(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); c, r, f = self.fixture(root)
            report = json.loads(r.read_bytes()); report.pop('receipt_sha256')
            report['decoded_cycles'] = 0; report['sequence_native_complete'] = False
            report['products'][0]['state'] = 'MISSING_NOT_ZERO'
            report['receipt_sha256'] = a.sha(a.canonical(report)); r.write_bytes(a.canonical(report))
            with self.assertRaises(ValueError): a.capture(c,r,root,root/'x.zip')
            f.unlink(); out = a.capture(c,r,root,root/'x.zip')
            self.assertEqual(out['manifest']['decoded_cycles'],0)
            self.assertFalse(out['manifest']['sequence_native_complete'])

    def test_policy(self):
        t = datetime(2026,12,20,13,tzinfo=timezone.utc)
        self.assertEqual(a.policy(t,None,0,7,'UNKNOWN')['transport_state'],'UNAVAILABLE')
        q = a.policy(t,t-timedelta(minutes=50),1,7,'UNKNOWN')
        self.assertEqual(q['transport_state'],'PARTIAL'); self.assertEqual(q['fci_interval_minutes'],10)
        self.assertTrue(q['hot_cache_candidate']); self.assertFalse(q['schedule_installed'])
        self.assertEqual(a.policy(t,t-timedelta(minutes=10),7,7,'CALM')['transport_state'],'FRESH')
        self.assertEqual(a.policy(t,t-timedelta(minutes=30),7,7,'CALM')['transport_state'],'DELAYED')
        self.assertFalse(a.policy(t,t-timedelta(minutes=91),7,7,'ALERT')['hot_cache_candidate'])
        with self.assertRaises(ValueError): a.policy(t,t+timedelta(seconds=1),1,7,'UNKNOWN')


if __name__ == '__main__': unittest.main()
