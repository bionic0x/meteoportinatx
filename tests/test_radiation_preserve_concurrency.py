"""Keep unprivileged archive contract runs out of the trusted writer queue."""
from pathlib import Path
import unittest


class RadiationPreserveConcurrency(unittest.TestCase):
    def test_isolated_pr_group_and_trusted_writer(self):
        path = Path(__file__).resolve().parents[1] / ".github/workflows/alp-radiation-drive-preserve.yml"
        text = path.read_text()
        self.assertIn("github.event_name == 'pull_request' && format('pr-{0}', github.event.pull_request.number)", text)
        self.assertIn("|| 'main'", text)
        # Only unprivileged superseded PR runs may cancel; trusted main never cancels a running writer.
        self.assertIn("cancel-in-progress: ${{ github.event_name == 'pull_request' }}", text)
        self.assertNotIn("cancel-in-progress: true", text)
        contract, writer = text.split("\n  preserve:", 1)
        self.assertNotIn("secrets.", contract)
        self.assertIn("github.repository == 'bionic0x/meteoportinatx'", writer)
        self.assertIn("github.ref == 'refs/heads/main'", writer)
        self.assertIn("(github.event_name == 'push' || github.event_name == 'workflow_dispatch' || github.event_name == 'schedule')", writer)
        self.assertIn("vars.GDRIVE_ARCHIVE == 'activo'", writer)
