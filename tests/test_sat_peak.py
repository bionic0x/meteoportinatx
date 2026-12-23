import unittest
from types import SimpleNamespace
from datetime import datetime
from scripts.sat_peak import slots, start


class Peak(unittest.TestCase):
    def test_timezone(self):
        self.assertEqual(start(5).hour, 3)
        with self.assertRaises(ValueError):
            start(7)

    def test_edges(self):
        products = [
            SimpleNamespace(sensing_end=datetime(2026, 10, 19, h, m, 27))
            for h, m in [(2, 59), (3, 9), (3, 19), (3, 59), (4, 9)]
        ]
        self.assertEqual(sorted(slots(products, 5)), [0, 1, 5])
        with self.assertRaises(ValueError):
            slots(products * 2, 5)
