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
        for required in ("stage-public-snapshot:", "deploy-verified-snapshot:", "needs: stage-public-snapshot", "timeout-minutes: 12", "timeout-minutes: 16",
                         "export --domain portinatx", "export --domain pirineo",
                         "scripts/build_site.py --max-age-hours 4",
                         "Prohibit state/credentials and validate static output",
                         "Verify published Pirineo files against staged content"):
            self.assertIn(required, pages)
        stage = pages.split("\n  stage-public-snapshot:\n", 1)[1].split("\n  deploy-verified-snapshot:\n", 1)[0]
        deploy = pages.split("\n  deploy-verified-snapshot:\n", 1)[1]
        for marker in ("pages: write", "id-token: write", "actions/deploy-pages@", "actions/upload-pages-artifact@"):
            self.assertNotIn(marker, stage)
            self.assertIn(marker, deploy)
        self.assertIn("scripts/pages_handoff.py seal", stage)
        self.assertIn("scripts/pages_handoff.py restore", deploy)
        self.assertIn("github.ref == 'refs/heads/main'", stage)
        self.assertIn("github.ref == 'refs/heads/main'", deploy)
        self.assertIn("name: github-pages", stage)
        self.assertIn("name: github-pages", deploy)
        self.assertIn("!cancelled()", deploy)
        self.assertIn("vars.PAGES_VERIFIED_SNAPSHOT_REUSE == 'activo'", deploy)
        self.assertIn("needs.stage-public-snapshot.outputs.timeout_eligible == 'true'", deploy)
        self.assertIn('if [ "$rc" = 124 ]', stage)
        self.assertIn("scripts/pages_prior_snapshot.py", deploy)
        self.assertIn("Build optional shadow explorer", shadow)
        self.assertNotIn("pages: write", shadow)
        self.assertNotIn("deploy-pages", shadow)

if __name__ == "__main__":
    unittest.main()
