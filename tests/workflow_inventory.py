from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import audit_workflows as a  # noqa: E402


class WorkflowInventory(unittest.TestCase):
    def inspect(self,source):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.yml"
            p.write_text(source)
            return a.inspect(p)

    def test_on_is_not_yaml_boolean_and_guard_does_not_prove_safety(self):
        row=self.inspect("on: [pull_request, workflow_dispatch]\npermissions: {contents: write}\njobs:\n  p:\n    if: github.ref == 'refs/heads/main'\n    steps: [{uses: actions/checkout@v4}]\n")
        self.assertIn("pull_request",row["events"])
        self.assertIn("PR_WRITE_CAPABLE",{f["kind"] for f in row["flags"]})
        self.assertTrue(next(f for f in row["flags"] if f["kind"]=="PR_WRITE_CAPABLE")["has_job_guard"])

    def test_read_only_explicit_job_overrides_write_default(self):
        row=self.inspect("on: pull_request\npermissions: write-all\njobs:\n  p:\n    permissions: {contents: read}\n    steps: [{uses: 'actions/checkout@0123456789012345678901234567890123456789', with: {persist-credentials: false}}]\n")
        self.assertEqual(row["flags"],[])

    def test_duplicate_mapping_fails(self):
        with self.assertRaises(ValueError):
            self.inspect("on: pull_request\non: push\njobs: {}\n")
