"""#248: una descarga colgada se corta y se repite una vez; un error normal no se repite."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_with_hang_retry.py"
CHILD = """
import pathlib, sys, time
log = pathlib.Path(sys.argv[1]); n = len(log.read_text()) if log.exists() else 0
log.write_text("x" * (n + 1))
plan = sys.argv[2].split(",")[n]
time.sleep(60) if plan == "hang" else sys.exit(int(plan))
"""


class HangRetry(unittest.TestCase):
    def go(self, plan):
        with tempfile.TemporaryDirectory() as d:
            log, summary = Path(d) / "log", Path(d) / "summary"
            done = subprocess.run(
                [sys.executable, str(SCRIPT), "--first", "3", "--second", "3", "--",
                 sys.executable, "-c", CHILD, str(log), plan],
                capture_output=True, text=True, timeout=40, env={"GITHUB_STEP_SUMMARY": str(summary)})
            return done.returncode, len(log.read_text()), summary.exists()

    def test_only_a_hang_is_repeated_and_only_once(self):
        for plan, expected in (("0", (0, 1, False)), ("7,0", (7, 1, False)), ("hang,0", (0, 2, True)),
                               ("hang,5", (5, 2, True)), ("hang,hang,0", (124, 2, True))):
            with self.subTest(plan):
                self.assertEqual(self.go(plan), expected)

    def test_both_attempts_fit_in_the_step_limit(self):
        text = (ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
        step = text.split("- name: Acquire mountain observations and forecasts (bounded)\n")[1].split("- name:")[0]
        first, second = map(int, re.search(r"--first (\d+) --second (\d+) -- python -u src/nowcast.py export "
                                           r"--domain pirineo\n", step).groups())
        minutes = int(re.search(r"timeout-minutes: (\d+)", step).group(1))
        self.assertGreater(first, 512)  # la descarga correcta más lenta de las 100 medidas hasta el 24-12-2026
        self.assertLessEqual(first + second + 30, minutes * 60)


if __name__ == "__main__":
    unittest.main()
