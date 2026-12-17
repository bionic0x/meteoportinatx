"""The experimental Ax job must not delay or gate either published domain."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / ".github/workflows/deploy.yml"
SHADOW = ROOT / ".github/workflows/ax-experimental.yml"

class PagesIsolation(unittest.TestCase):
    def test_isolation_and_gates(self):
        pages = PAGES.read_text(encoding="utf-8")
        shadow = SHADOW.read_text(encoding="utf-8")
        for forbidden in ("  ax-experimental:", "needs: ax-experimental",
                          "ax-public-", "Stage optional experimental Ax explorer"):
            self.assertNotIn(forbidden, pages)
        for required in ("export-and-deploy:", "timeout-minutes: 12", "timeout-minutes: 16",
                         "export --domain portinatx", "export --domain pirineo",
                         "scripts/build_site.py --max-age-hours 4",
                         "Prohibit state/credentials and validate static output",
                         "Verify published Pirineo files against staged content"):
            self.assertIn(required, pages)
        self.assertIn("Build optional shadow explorer", shadow)
        self.assertNotIn("pages: write", shadow)
        self.assertNotIn("deploy-pages", shadow)

if __name__ == "__main__":
    unittest.main()
