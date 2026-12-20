"""Only redundant PR regression revisions may cancel one another."""
from pathlib import Path
import unittest


class UnifiedRegressionConcurrency(unittest.TestCase):
    def test_scoped_pr_cancellation(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text()
        header = workflow.split("\njobs:", 1)[0]
        self.assertIn("format('pr-{0}', github.event.pull_request.number)", header)
        self.assertIn("format('run-{0}', github.run_id)", header)
        self.assertIn("cancel-in-progress: ${{ github.event_name == 'pull_request' }}", header)
        self.assertIn("unified-regression-", header)
