import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import geo_obs_li_hourly as h

HAS_LIBS = all(importlib.util.find_spec(x) is not None for x in ('h5py','numpy','pyproj'))


def fixture(start='2026-12-20T12:00:00Z',end='2026-12-20T13:00:00Z'):
    name = 'W_XX-EUMETSAT-Darmstadt,IMG+SAT,MTI1+LI-2-LFL--FD--x-x--ARC-x_C_EUMT_20261220121021_L2PF_OPE_20261220120003_20261220121003_N__O_0073_0000'
    return json.dumps({'type':'FeatureCollection','totalResults':1,'startIndex':0,
        'queries':{'request':[{'eo:parentIdentifier':'EO:EUM:DAT:0691','time:start':start,'time:end':end}]},
        'features':[{'type':'Feature','id':name,'properties':{'identifier':name,
        'parentIdentifier':'EO:EUM:DAT:0691','date':'2026-12-20T12:00:03Z/2026-12-20T12:10:03Z',
        'extraInformation':{'md5':'0'*32}}}]}).encode()


class WindowTests(unittest.TestCase):
    def test_maturity_and_utc(self):
        a,b=h.window(datetime(2026,12,20,13,4,tzinfo=timezone.utc))
        self.assertEqual(a.hour,11);self.assertEqual(b.hour,12)
        a,b=h.window(datetime(2026,12,20,13,5,tzinfo=timezone.utc))
        self.assertEqual(a.hour,12);self.assertEqual(b.hour,13)
        self.assertIn('pi=EO%3AEUM%3ADAT%3A0691',h.url_for(a,b))
        with self.assertRaises(ValueError):h.window(datetime(2026,12,20,13))


@unittest.skipUnless(HAS_LIBS,'optional scientific libraries; required in dedicated CI')
class HourlyTests(unittest.TestCase):
    def test_local_never_downloads_and_retains_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); cat=root/'catalogue';cat.write_bytes(fixture())
            for _ in range(2):
                r=h.run(root/'private',catalogue_path=cat,download=lambda *_:self.fail('network'))
                self.assertEqual(r['state'],'CAPTURE_RESTORED_NO_DECODED_DATA')
                self.assertEqual(r['decoded_cycles'],0);self.assertFalse(r['sequence_native_complete'])
                self.assertFalse(r['acquisition_attempted']);self.assertFalse(r['recurring_restore_verified'])
            self.assertEqual(len(list((root/'private').glob('capture-*/hourly-receipt.json'))),2)

    def test_live_wrong_interval_blocks_download(self):
        with tempfile.TemporaryDirectory() as d:
            r=h.run(Path(d),live=True,now=datetime(2026,12,20,14,5,tzinfo=timezone.utc),
                    fetch=lambda _:fixture(),download=lambda *_:self.fail('wrong interval'))
            self.assertEqual(r['state'],'UNKNOWN');self.assertFalse(r['acquisition_attempted'])
            self.assertEqual(len(list(Path(d).glob('capture-*/catalogue.original'))),1)

    def test_live_download_failure_preserves_metadata_and_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            r=h.run(Path(d),live=True,now=datetime(2026,12,20,13,5,tzinfo=timezone.utc),
                    fetch=lambda _:fixture(),download=lambda *_:3)
            self.assertEqual(r['acquisition_exit_code'],3)
            self.assertEqual(r['state'],'CAPTURE_RESTORED_NO_DECODED_DATA')
            self.assertFalse(r['provider_auth_verified']);self.assertFalse(r['drive_persisted'])


if __name__=='__main__':unittest.main()
