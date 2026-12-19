"""Keep unprivileged archive contract runs out of the trusted writer queue."""
from pathlib import Path
import unittest


class RadiationPreserveConcurrency(unittest.TestCase):
    def test_isolated_pr_group_and_trusted_writer(self):
        path = Path(__file__).resolve().parents[1] / ".github/workflows/alp-radiation-drive-preserve.yml"
        text = path.read_text()
        self.assertIn("github.event_name == 'pull_request' && format('alp-radiation-drive-preserve-pr-{0}', github.run_id)", text)
        self.assertIn("|| 'alp-radiation-drive-preserve-main'", text)
        self.assertIn("cancel-in-progress: false", text)
        contract, writer = text.split("\n  preserve:", 1)
        self.assertNotIn("secrets.", contract)
        self.assertIn("github.repository == 'bionic0x/meteoportinatx'", writer)
        self.assertIn("github.ref == 'refs/heads/main'", writer)
        self.assertIn("(github.event_name == 'push' || github.event_name == 'workflow_dispatch')", writer)
        self.assertIn("vars.GDRIVE_ARCHIVE == 'activo'", writer)
