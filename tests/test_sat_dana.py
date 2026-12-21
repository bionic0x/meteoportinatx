import unittest
from scripts.sat_dana import aggregate, origin, local


class Replay(unittest.TestCase):
    def test_timezone(self):
        self.assertEqual(local(origin(17)), "2026-10-17T00:00:00+02:00")
        self.assertEqual(origin(20) - origin(17), 3 * 86400)

    def test_boundaries_and_gaps(self):
        t = origin(18)
        rows = [
            [1, t, 0, 10],
            [1, t, 0, 10],
            [2, t + 600, 0, 30],
            [3, t - 1, 0, 0],
            [4, t + 86400, 0, 1],
        ]
        r = aggregate(
            18,
            [(t, t + 600, rows), (t + 600, t + 1200, []), (t + 1201, t + 86400, [])],
            lambda *args: args[-1],
        )
        self.assertEqual(r["valid"], 143)
        self.assertEqual(r["totals"], [1, 2, 2, 2, 2])
        self.assertEqual(r["peak"]["start"], local(t))
        self.assertIsNone(r["series"][2]["counts"])
        self.assertEqual(r["series"][3]["counts"], [0] * 5)

    def test_missing(self):
        r = aggregate(19, [], None)
        self.assertIsNone(r["totals"])
        self.assertIsNone(r["peak"])
