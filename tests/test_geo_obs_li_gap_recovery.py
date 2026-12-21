import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import sys

runner=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(runner/'scripts'),str(runner/'src')]
import geo_obs_li_archive as a
import geo_obs_li_hourly as h
import li_gap_recovery as g

START=g.utc_hour('2026-12-21T00:00:00Z'); END=START+6*g.HOUR
NOW=datetime(2026,12,21,8,21,tzinfo=timezone.utc)

def synthetic_snapshot(root, archive):
    import hashlib
    name = 'W_XX-EUMETSAT-Darmstadt,IMG+SAT,MTI1+LI-2-LFL--FD--x-x--ARC-x_C_EUMT_20261220121021_L2PF_OPE_20261220120003_20261220121003_N__O_0073_0000'
    cat=b'synthetic catalogue'; native=b'synthetic native bytes, not a decoded LI product'
    c=root/'fixture-catalogue'; r=root/'fixture-replay'; f=root/(name+'.zip'); z=root/'fixture.zip'
    c.write_bytes(cat); f.write_bytes(native)
    report=dict(catalogue_sha256=archive.sha(cat),catalogue_cycles=1,decoded_cycles=1,sequence_native_complete=True,
                operational=False,ledger_eligible=False,query_start='2026-12-20T12:00:00+00:00',query_end='2026-12-20T13:00:00+00:00',
                catalogue_contiguous=True,catalogue_query_covered=True,products=[dict(product=name,state='NATIVE_DIAGNOSTIC_ONLY',sha256=archive.sha(native),md5=hashlib.md5(native).hexdigest(),bytes=len(native))])
    report['receipt_sha256']=archive.sha(archive.canonical(report));r.write_bytes(archive.canonical(report));archive.capture(c,r,root,z)
    return z


class Recovery(unittest.TestCase):
    def fixture(self,root,i,state):
        d=root/('capture-'+f'{i+1:032x}');d.mkdir()
        t=START+i*g.HOUR
        r=dict(schema='li-hourly-attempt-v1',state=state,query_start=t.isoformat(),query_end=(t+g.HOUR).isoformat(),operational=False,ledger_eligible=False,decoded_cycles=1)
        r['receipt_sha256']=a.sha(a.canonical(r)); (d/'hourly-receipt.json').write_bytes(a.canonical(r));return d,r

    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); self.fixture(root,0,'CAPTURE_RESTORED_PARTIAL');self.fixture(root,2,'UNKNOWN')
            result=g.plan(root,START,END,NOW,a)
            self.assertEqual([x['state'] for x in result['windows']],['PARTIAL_REPORTED','MISSING_NO_RECEIPT','UNKNOWN_OR_NO_DATA','MISSING_NO_RECEIPT','MISSING_NO_RECEIPT','MISSING_NO_RECEIPT'])
            self.assertFalse(result['recurring_restore_verified'])

    def test_forged_complete_not_promoted(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); self.fixture(root,0,'CAPTURE_RESTORED_COMPLETE')
            result=g.plan(root,START,END,NOW,a)
            self.assertEqual(result['windows'][0]['state'],'UNKNOWN_OR_NO_DATA');self.assertEqual(len(result['rejected']),1)

    def test_receipt_tampering(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder,r=self.fixture(root,0,'UNKNOWN');r['decoded_cycles']=7
            (folder/'hourly-receipt.json').write_text(json.dumps(r))
            self.assertEqual(len(g.plan(root,START,END,NOW,a)['rejected']),1)

    def test_exact_backfill_window(self):
        def fake(root,live,now):
            self.assertTrue(live); self.assertEqual(h.window(now),(START,START+g.HOUR))
            return dict(query_start=START.isoformat(),query_end=(START+g.HOUR).isoformat(),state='CAPTURE_RESTORED_COMPLETE')
        self.assertEqual(g.recover(Path('/private'),START,NOW,SimpleNamespace(run=fake))['state'],'CAPTURE_RESTORED_COMPLETE')

    def test_bounds_and_maturity(self):
        for bad in ['2026-12-21T01:30:00Z','2026-12-21T01:00:00+01:00','2026-12-21T01:00:00']:
            with self.assertRaises(ValueError):g.utc_hour(bad)
        with self.assertRaises(ValueError):g.interval(START,START+25*g.HOUR,NOW)
        with self.assertRaises(ValueError):g.interval(START,START+9*g.HOUR,NOW)

    def test_lock_contention(self):
        import fcntl
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with (root/'hourly.lock').open('a') as lock:
                fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
                with self.assertRaises(BlockingIOError):
                    g.recover(root,START,NOW,h)
            self.assertEqual(list(root.glob('capture-*')),[])

    def test_real_archived_complete(self):
        # Construct only the attempt wrapper over an unchanged owner archive; no new native data.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/('capture-'+'a'*32);folder.mkdir();source=Path(os.environ['LI_TEST_ARCHIVE']) if os.environ.get('LI_TEST_ARCHIVE') else synthetic_snapshot(root,a)
            info=a.verify(source); import zipfile
            with zipfile.ZipFile(source) as z: rep=json.loads(z.read('replay.json'))
            (folder/'snapshot.zip').write_bytes(source.read_bytes())
            r={k:rep[k] for k in ('query_start','query_end','catalogue_sha256','sequence_native_complete','decoded_cycles','catalogue_cycles','operational','ledger_eligible')}
            r.update(schema='li-hourly-attempt-v1',state='CAPTURE_RESTORED_COMPLETE',snapshot_sha256=info['archive_sha256'],replay_receipt_sha256=rep['receipt_sha256']);r['receipt_sha256']=a.sha(a.canonical(r));(folder/'hourly-receipt.json').write_bytes(a.canonical(r))
            row=g.plan(root,g.utc_hour(rep['query_start']),g.utc_hour(rep['query_end']),NOW,a)['windows'][0]
            self.assertEqual(row['state'],'COMPLETE_LOCAL_ARCHIVE_VERIFIED')
            r['query_start']=(g.utc_hour(rep['query_start'])-g.HOUR).isoformat(); r['query_end']=rep['query_start'];r.pop('receipt_sha256');r['receipt_sha256']=a.sha(a.canonical(r));(folder/'hourly-receipt.json').write_bytes(a.canonical(r))
            self.assertNotEqual(g.plan(root,g.utc_hour(r['query_start']),g.utc_hour(r['query_end']),NOW,a)['windows'][0]['state'],'COMPLETE_LOCAL_ARCHIVE_VERIFIED')

if __name__=='__main__':unittest.main()
