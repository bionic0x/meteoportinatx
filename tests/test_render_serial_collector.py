import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nowcast_backend as b


class Clock:
    def __init__(self):
        self.t = 0

    def now(self):
        return self.t


class Stop:
    def __init__(self, clock):
        self.clock = clock
        self.done = False

    def is_set(self):
        return self.done

    def wait(self, seconds):
        self.clock.t += seconds
        return self.done


class SerialScheduler(unittest.TestCase):
    def test_long_collection_does_not_starve_other_domain(self):
        with TemporaryDirectory() as td:
            service = b.Service(Path(td), intervals={"portinatx": 300, "pirineo": 10800})
            clock = Clock()
            service.stop = Stop(clock)
            calls = []
            def collect(domain):
                calls.append((domain, clock.t))
                clock.t += 700 if domain == "pirineo" else 450
                if len(calls) == 4:
                    service.stop.done = True
            service.collect_once = collect
            service.serial_loop(clock.now)
            self.assertEqual({d for d, _ in calls[:2]}, set(b.DOMAINS))
            self.assertEqual(len(calls), 4)
            self.assertTrue(all(beg2 > beg1 for (_, beg1), (_, beg2) in zip(calls, calls[1:])))
            self.assertEqual(sum(d == "pirineo" for d, _ in calls), 1)

    def test_opt_in_launches_one_thread(self):
        with TemporaryDirectory() as td:
            service = b.Service(Path(td))
            with patch.dict("os.environ", {"NOWCAST_SERIAL_COLLECTORS": "1"}), patch.object(b.threading, "Thread") as thread:
                service.start()
                thread.assert_called_once_with(target=service.serial_loop, daemon=True, name="collector-serial")
                thread.return_value.start.assert_called_once()

    def test_default_preserves_parallel_workers(self):
        with TemporaryDirectory() as td:
            service = b.Service(Path(td))
            with patch.dict("os.environ", {"NOWCAST_SERIAL_COLLECTORS": "0"}), patch.object(b.threading, "Thread") as thread:
                service.start()
                self.assertEqual(thread.call_count, len(b.DOMAINS))


if __name__ == "__main__":
    unittest.main()
