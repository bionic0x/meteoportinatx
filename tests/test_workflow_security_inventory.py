import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_YAML=importlib.util.find_spec('yaml') is not None
if HAS_YAML:
    import workflow_security_inventory as v


@unittest.skipUnless(HAS_YAML,'PyYAML required for dedicated inventory gate')
class Inventory(unittest.TestCase):
    def fixture(self,tmp,source):
        p=Path(tmp)/'.github'/'workflows'/'fixture.yml'
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(source)
        return p

    def test_pr_write_secrets_and_fixed_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.fixture(tmp,"""on: [pull_request, workflow_dispatch]
permissions: {contents: read}
jobs:
  test:
    permissions: {contents: write}
    env:
      TOKEN: ${{ secrets.TEST_SECRET }}
    steps:
      - uses: actions/download-artifact@v4
        with:
          run-id: 123456789
      - run: gh api repos/o/r/actions/artifacts/1234567890/zip
""")
            row=v.scan(p)
            self.assertEqual(row['events'],['pull_request','workflow_dispatch'])
            self.assertEqual(row['jobs'][0]['write_scopes'],['contents'])
            self.assertIn('PR_SENSITIVE_REVIEW',row['jobs'][0]['flags'])
            self.assertIn('DISPATCH_BRANCH_REVIEW',row['jobs'][0]['flags'])
            self.assertEqual(row['fixed_run_ids'],['123456789'])
            self.assertEqual(row['direct_artifact_ids'],['1234567890'])
            self.assertNotIn('TEST_SECRET',str(row))

    def test_fixed_run_as_default_of_a_manual_input_is_still_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.fixture(tmp,"""on: workflow_dispatch
jobs:
  replay:
    steps:
      - uses: actions/download-artifact@v4
        with:
          run-id: ${{ inputs.source_run_id || '123456789' }}
      - uses: actions/download-artifact@v4
        with:
          run-id: ${{ inputs.capture_run_id }}
""")
            self.assertEqual(v.scan(p)['fixed_run_ids'],['123456789'])

    def test_inherited_permissions_and_reusable(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.fixture(tmp,"""on: pull_request
jobs:
  delegated:
    uses: o/r/.github/workflows/test.yml@main
    secrets: inherit
""")
            r=v.scan(p)['jobs'][0]
            self.assertEqual(r['permissions'],'INHERITED_UNKNOWN')
            self.assertIn('PR_SENSITIVE_REVIEW',r['flags'])
            self.assertIn('REUSABLE_WORKFLOW_REVIEW',r['flags'])

    def test_guard_marker_not_policy_attestation(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.fixture(tmp,"""on: workflow_dispatch
permissions: read-all
jobs:
  live:
    if: github.ref == 'refs/heads/main'
    env:
      TOKEN: ${{ secrets.TEST_SECRET }}
    steps:
      - run: echo ok
""")
            r=v.inventory(Path(tmp))
            self.assertEqual(r['parsed_count'],1)
            self.assertTrue(r['workflows'][0]['jobs'][0]['main_guard_marker'])
            self.assertFalse(r['effective_permissions_verified'])
            self.assertFalse(r['all_security_issues_closed'])

    def test_malformed_workflow_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.fixture(tmp,'on: [pull_request\njobs:')
            r=v.inventory(Path(tmp))
            self.assertEqual(r['parsed_count'],0)
            self.assertEqual(len(r['errors']),1)

    def test_archivists_same_repo_main_only(self):
        root=Path(__file__).resolve().parents[1]
        for name in ('archive.yml','archive-verify.yml'):
            p=root/'.github'/'workflows'/name
            text=p.read_text()
            self.assertIn("github.repository == 'bionic0x/meteoportinatx'",text)
            self.assertIn("github.ref == 'refs/heads/main'",text)
            self.assertIn("github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'",text)
            self.assertIn('persist-credentials: false',text)
            self.assertEqual(set(v.scan(p)['events']),{'schedule','workflow_dispatch'})


if __name__=='__main__':unittest.main()
