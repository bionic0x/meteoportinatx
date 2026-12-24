"""Las descargas de radar con credenciales solo pueden lanzarse a mano y con confirmación."""
from pathlib import Path
import re
import unittest

FLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
CASES = {
    "alp-s1c-safe-stream-pilot.yml": "descargar-safe",
    "alp-xema-s1c-reference-context.yml": "descargar-xema",
}


class ProtectedResearchDispatch(unittest.TestCase):
    def test_only_confirmed_manual_dispatch_reaches_secrets(self):
        for name, phrase in CASES.items():
            with self.subTest(name):
                text = (FLOWS / name).read_text(encoding="utf-8")
                events = re.search(r"^on:\n(.*?)^\S", text, re.S | re.M).group(1)
                self.assertEqual(re.findall(r"^  [\"']?([^\s#:\"']+)[\"']?\s*:", events, re.M), ["pull_request", "workflow_dispatch"])
                self.assertRegex(events, r"confirmar:\n(?: {8}.*\n)* {8}default: ''\n")
                self.assertEqual(text.count("  protected-read:\n"), 1)
                public, protected = text.split("  protected-read:\n")
                self.assertNotRegex(public, r"secrets\b")
                self.assertNotRegex(text, r":\s*write\b|write-all")
                self.assertIn("secrets.", protected)
                self.assertNotRegex(protected, r"(?m)^  \S")
                self.assertIn("\n    environment: cdse-research\n", protected)
                guard, = re.findall(r"^    if: (.*)$", protected, re.M)
                self.assertNotIn("||", guard)
                for part in ("github.repository == 'bionic0x/meteoportinatx'", "github.run_attempt == 1",
                             "github.event_name == 'workflow_dispatch'", f"inputs.confirmar == '{phrase}'",
                             "github.ref == 'refs/heads/geo-obs-01-contract-probe'", "vars.GDRIVE_ARCHIVE == 'activo'"):
                    self.assertIn(part, guard.split(" && "))


if __name__ == "__main__":
    unittest.main()
