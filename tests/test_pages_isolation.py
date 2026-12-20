"""The experimental Ax job must not delay or gate either published domain."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / ".github/workflows/deploy.yml"
SHADOW = ROOT / ".github/workflows/ax-experimental.yml"

class PagesIsolation(unittest.TestCase):
    def test_regional_research_does_not_trigger_pages(self):
        pages = PAGES.read_text(encoding="utf-8")
        self.assertIn("      - '!scripts/regional_grid_*.py'", pages)
        self.assertLess(pages.index("      - 'scripts/**'"),
                        pages.index("      - '!scripts/regional_grid_*.py'"))
        self.assertIn("      - 'src/**'", pages)
        self.assertIn("  workflow_dispatch:", pages)
        self.assertIn("  schedule:", pages)
        for workflow in (ROOT / ".github/workflows").glob("regional-grid-*.yml"):
            content = workflow.read_text(encoding="utf-8")
            self.assertNotIn("pages: write", content, workflow.name)
            self.assertNotIn("actions/deploy-pages@", content, workflow.name)
            self.assertNotIn("actions/upload-pages-artifact@", content, workflow.name)

    def test_isolation_and_gates(self):
        pages = PAGES.read_text(encoding="utf-8")
        shadow = SHADOW.read_text(encoding="utf-8")
        for forbidden in ("  ax-experimental:", "needs: ax-experimental",
                          "ax-public-", "Stage optional experimental Ax explorer"):
            self.assertNotIn(forbidden, pages)
        for required in ("export-and-deploy:", "timeout-minutes: 12", "timeout-minutes: 18", "timeout-minutes: 45",
                         "export --domain portinatx", "export --domain pirineo",
                         "scripts/build_site.py --max-age-hours 4",
                         "Prohibit state/credentials and validate static output",
                         "Verify published Pirineo files against staged content"):
            self.assertIn(required, pages)
        mountain = pages.split("- name: Acquire mountain observations and forecasts (bounded)", 1)[1].split("\n      - name:", 1)[0]
        self.assertIn("timeout-minutes: 18", mountain)
        self.assertNotIn("continue-on-error", mountain)
        self.assertIn("python -u src/nowcast.py export --domain pirineo", mountain)
        self.assertIn("python scripts/build_site.py --max-age-hours 4", pages)
        self.assertIn("Build optional shadow explorer", shadow)
        self.assertNotIn("pages: write", shadow)
        self.assertNotIn("deploy-pages", shadow)

if __name__ == "__main__":
    unittest.main()
