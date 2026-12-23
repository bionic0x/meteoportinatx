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

    def test_stuck_run_stops_blocking(self):
        now = w.dt.datetime.fromisoformat("2026-12-21T11:00:00+00:00")
        done = dict(createdAt="2026-12-21T10:50:00Z", event="schedule", status="completed")
        for status in ("queued", "in_progress", "waiting"):
            stuck = dict(done, status=status)
            self.assertFalse(w.due([done, dict(stuck, createdAt="2026-12-21T10:30:00Z")], now))
            with patch("builtins.print") as log:
                self.assertTrue(w.due([done, dict(stuck, createdAt="2026-12-21T10:29:59Z")], now))
            self.assertIn("Ignoring stuck run", log.call_args[0][0])
            recent = dict(done, createdAt="2026-12-21T10:57:00Z")
            with patch("builtins.print"):
                self.assertFalse(w.due([dict(stuck, createdAt="2026-12-20T10:00:00Z"), recent], now))

    def test_bounded(self):
        with patch.object(w, "tick") as tick, patch.object(w.time, "sleep") as sleep:
            w.watch()
            self.assertEqual(tick.call_count, 6)
            self.assertEqual(sleep.call_count, 6)

    def test_automatic_dispatch(self):
        runs = b'[{"createdAt":"2000-01-01T10:00:00Z","event":"schedule","status":"completed"}]'
        with patch.object(w.subprocess, "check_output", return_value=runs), \
             patch.object(w.subprocess, "run") as call:
            w.tick()
            self.assertEqual(call.call_args[0][0][-4:], ["--ref","main","-f","adaptive=true"])
