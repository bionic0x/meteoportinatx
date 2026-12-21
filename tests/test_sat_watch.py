import unittest
from unittest.mock import patch
from scripts import sat_watch as w


class Watch(unittest.TestCase):
    def test_due(self):
        now = w.dt.datetime.fromisoformat("2026-12-21T11:00:00+00:00")
        run = dict(createdAt="2026-12-21T10:50:00Z", event="schedule", status="completed")
        self.assertTrue(w.due([run], now))
        self.assertFalse(w.due([run, dict(run, status="queued")], now))
        self.assertFalse(w.due([dict(run, createdAt="2026-12-21T10:57:00Z")], now))
        with self.assertRaises(ValueError):
            w.due([], now)

    def test_bounded(self):
        with patch.object(w, "tick") as tick, patch.object(w.time, "sleep") as sleep:
            w.watch()
            self.assertEqual(tick.call_count, 6)
            self.assertEqual(sleep.call_count, 6)
