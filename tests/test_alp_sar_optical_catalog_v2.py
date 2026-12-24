"""Offline regression for metadata-only CMR diagnostics."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
try:
    import requests
except ImportError as exc:
    raise unittest.SkipTest("SAR research dependencies: sar-research-tests.yml") from exc

spec = importlib.util.spec_from_file_location(
    "alp_sar_optical_catalog_v2",
    Path(__file__).resolve().parents[1] / "scripts" / "alp_sar_optical_catalog_v2.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class OpticalV2Tests(unittest.TestCase):
    def test_collection_exact(self):
        cid, version = m.COLLECTIONS['MOD10A1']
        entries = [{'id': cid, 'short_name': 'MOD10A1', 'version_id': '61'}]
        self.assertTrue(m.collection_matches(entries, 'MOD10A1', cid, version))
        self.assertFalse(m.collection_matches(entries, 'MOD10A1', cid, 7))
        self.assertFalse(m.collection_matches(entries * 2, 'MOD10A1', cid, version))

    def test_padded_version(self):
        cid, version = m.COLLECTIONS['VNP10A1']
        self.assertTrue(m.collection_matches([{'id': cid, 'short_name': 'VNP10A1', 'version_id': '002'}], 'VNP10A1', cid, version))

    def test_bbox(self):
        p = m.granule_params('C1', '2026-12-17', 'bbox')
        self.assertEqual(p['temporal'], '2026-12-17T00:00:00Z,2026-12-18T00:00:00Z')
        self.assertEqual(p['bounding_box'], m.BBOX)
        self.assertNotIn('version', p)

    def test_tile(self):
        p = m.granule_params('C1', '2024-02-29', 'tile')
        self.assertEqual(p['readable_granule_name[]'], '*.A2024060.h18v04.*')
        self.assertNotIn('bounding_box', p)

    def run_query(self, entries, hits, http_error=False):
        session, response = Mock(), Mock()
        session.get.return_value = response
        response.json.return_value = {'feed': {'entry': entries}}
        response.content = json.dumps(response.json.return_value).encode()
        response.status_code = 503 if http_error else 200
        response.headers = {'CMR-Hits': str(hits)}
        if http_error:
            response.raise_for_status.side_effect = requests.HTTPError('unavailable')
        with tempfile.TemporaryDirectory() as tmp:
            row, values = m.query(session, Path(tmp), 'q', 'granules', {})
            self.assertEqual((Path(tmp) / 'q.json').read_bytes(), response.content)
            return row, values

    def test_empty(self):
        row, entries = self.run_query([], 0)
        self.assertEqual(row['status'], 'NO_MATCH')
        self.assertEqual(entries, [])

    def test_positive(self):
        row, entries = self.run_query([{'id': 'G1'}], 1)
        self.assertEqual(row['status'], 'CATALOGUED')
        self.assertEqual(row['ids'], ['G1'])

    def test_incomplete(self):
        row, _ = self.run_query([{'id': 'G1'}], 2)
        self.assertEqual(row['status'], 'UNKNOWN')

    def test_duplicate(self):
        row, _ = self.run_query([{'id': 'G1'}, {'id': 'G1'}], 2)
        self.assertEqual(row['status'], 'UNKNOWN')

    def test_http_error(self):
        row, _ = self.run_query([], 0, True)
        self.assertEqual(row['status'], 'UNKNOWN')
        self.assertEqual(row['http_status'], 503)


if __name__ == '__main__':
    unittest.main()
