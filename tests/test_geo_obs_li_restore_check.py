import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import geo_obs_li_restore_check as r


class RestoreCheck(unittest.TestCase):
    def fixture(self, root):
        cat = root/'catalogue'; cat.write_bytes(b'synthetic')
        report = dict(catalogue_sha256=r.archive.sha(cat.read_bytes()),
                      catalogue_cycles=1, decoded_cycles=0,
                      sequence_native_complete=False, operational=False,
                      ledger_eligible=False, products=[dict(
                          product='W_XX-EUMETSAT-Darmstadt,IMG+SAT,MTI1+LI-2-LFL--FD--x-x--ARC-x_C_EUMT_20261220121021_L2PF_OPE_20261220120003_20261220121003_N__O_0073_0000',
                          state='MISSING_NOT_ZERO')])
        report['receipt_sha256']=r.archive.sha(r.archive.canonical(report))
        f=root/'replay.json'; f.write_bytes(r.archive.canonical(report))
        z=root/'archive.zip'; info=r.archive.capture(cat,f,root,z)
        return z,info['archive_sha256'],report

    def test_repeat_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); z,h,expected=self.fixture(root); j=root/'journal'
            def replay(cat,native):
                self.assertEqual(cat,b'synthetic');self.assertEqual(list(native.iterdir()),[])
                return expected
            for _ in range(2):
                out=r.restore_check(z,h,j,replay)
                self.assertEqual(out['state'],'RESTORED_REPLAY_MATCH')
                self.assertFalse(out['recurring_restore_verified'])
                self.assertFalse(out['sequence_native_complete'])
            self.assertEqual(len(list(j.glob('*.json'))),2)
            for f in j.glob('*.json'):
                receipt=json.loads(f.read_bytes()); sha=receipt.pop('receipt_sha256')
                self.assertEqual(sha,r.archive.sha(r.archive.canonical(receipt)))

    def test_mismatch_and_error_retained(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); z,h,expected=self.fixture(root); j=root/'journal'
            out=r.restore_check(z,'0'*64,j,lambda *_: self.fail('unexpected replay'))
            self.assertEqual(out['state'],'UNKNOWN')
            out=r.restore_check(z,h,j,lambda *_: {})
            self.assertEqual(out['state'],'UNKNOWN')
            self.assertEqual(len(list(j.glob('*.json'))),2)
            self.assertEqual(r.archive.sha(z.read_bytes()),h)


if __name__=='__main__':unittest.main()
