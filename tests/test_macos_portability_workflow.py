"""macOS runs apart from the regression, but stays mandatory to release."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from release_preflight import WORKFLOWS  # noqa: E402
from release_published_audit import required_runs  # noqa: E402

WF = ROOT / ".github/workflows"


class MacosPortability(unittest.TestCase):
    def setUp(self):
        self.macos = (WF / "macos-portability.yml").read_text(encoding="utf-8")
        self.ci = (WF / "ci.yml").read_text(encoding="utf-8")

    def test_runs_on_every_pr_and_main_push(self):
        trigger = self.macos.split("\npermissions:", 1)[0]
        self.assertIn("branches: [main]", trigger)
        self.assertIn("  pull_request:\n", trigger)
        self.assertNotIn("paths", trigger)
        self.assertIn("permissions:\n  contents: read\n", self.macos)
        self.assertNotIn("write", self.macos)

    def test_checks_are_kept_and_failures_not_hidden(self):
        self.assertNotIn("macos", self.ci)
        self.assertIn("runs-on: macos-latest", self.macos)
        self.assertNotIn("continue-on-error", self.macos)
        self.assertIn("METEO_REQUIRE_BROWSER: '1'", self.macos)
        for name in ("test_ledger_campaign", "test_pirineo_relieve", "test_pirineo_saber",
                     "test_browser_support", "test_public_fetch_browser"):
            self.assertIn(name + ".py", self.macos)

    def test_release_requires_macos(self):
        self.assertEqual(WORKFLOWS["macos"][1], ".github/workflows/macos-portability.yml")
        self.assertEqual(len({w for w, _ in WORKFLOWS.values()}), len(WORKFLOWS))
        preflight = (WF / "release-acceptance-preflight.yml").read_text(encoding="utf-8")
        self.assertIn('--macos "$MACOS_RUN"', preflight)
        audit = (WF / "release-published-audit.yml").read_text(encoding="utf-8")
        self.assertIn("MACOS_RUN: ${{ inputs.macos_run }}", audit)
        calls = [line for line in audit.splitlines() if "release_published_audit.py --sha" in line]
        self.assertEqual(len(calls), 2)
        for line in calls:
            self.assertIn('${MACOS_RUN:+--macos "$MACOS_RUN"}', line)

    def test_published_audit_by_version(self):
        self.assertEqual(required_runs("0.7.3", 1, 2), {"ci": 1, "pages": 2})
        self.assertEqual(required_runs("0.7.10", 1, 2, 3), {"ci": 1, "pages": 2, "macos": 3})
        for args in (("0.7.4", 1, 2), ("0.8.0", 1, 2), ("0.7.3", 1, 2, 3)):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    required_runs(*args)


if __name__ == "__main__":
    unittest.main()
