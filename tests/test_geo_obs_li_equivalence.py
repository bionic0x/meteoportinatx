import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import geo_obs_li_equivalence as e


def signed(r):
    r.pop('receipt_sha256', None)
    r['receipt_sha256'] = e.archive.sha(e.archive.canonical(r))
    return r


def fixture():
    return signed(dict(operational=False, ledger_eligible=False, catalogue_cycles=1,
                       products=[dict(product='synthetic', state='NATIVE_DIAGNOSTIC_ONLY',
                                      nearest_all_rows_m=200000.0, flash_rows=2,
                                      strict_radii_km={'250': 2})]))


class Equivalence(unittest.TestCase):
    def test_strict(self):
        a = fixture()
        self.assertTrue(e.compare(a, copy.deepcopy(a))['strict_match'])

    def test_tolerance_only(self):
        a = fixture(); b = copy.deepcopy(a)
        b['products'][0]['nearest_all_rows_m'] += 1e-9
        result = e.compare(a, signed(b))
        self.assertEqual(result['state'], 'NUMERIC_EQUIVALENCE_ONLY')
        self.assertFalse(result['strict_match'])
        self.assertFalse(result['operational'])
        self.assertEqual(len(result['distance_differences']), 1)

    def test_distance_outside_tolerance(self):
        a = fixture(); b = copy.deepcopy(a)
        b['products'][0]['nearest_all_rows_m'] += 1e-5
        with self.assertRaises(ValueError):
            e.compare(a, signed(b))

    def test_other_fields_never_tolerated(self):
        a = fixture()
        for field, value in [('flash_rows', 3), ('flash_rows', 2.0), ('strict_radii_km', {'250': 1}),
                             ('state', 'UNKNOWN'), ('nearest_all_rows_m', None)]:
            b = copy.deepcopy(a); b['products'][0][field] = value
            with self.assertRaises(ValueError):
                e.compare(a, signed(b))
        b = copy.deepcopy(a); b['catalogue_cycles'] = 2
        with self.assertRaises(ValueError):
            e.compare(a, signed(b))

    def test_invalid_hash(self):
        a = fixture(); b = copy.deepcopy(a)
        b['products'][0]['nearest_all_rows_m'] += 1e-9
        with self.assertRaises(ValueError):
            e.compare(a, b)


if __name__ == '__main__':
    unittest.main()
