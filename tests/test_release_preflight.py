import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from release_preflight import REPO, WORKFLOWS, validate_identity, validate_run, validate_remote_refs


class ReleasePreflightTests(unittest.TestCase):
    def fixture(self):
        workflow, path = WORKFLOWS["ci"]
        return {"id": 123, "workflow_id": workflow, "path": path,
                "head_sha": "a" * 40, "head_branch": "main", "event": "push",
                "status": "completed", "conclusion": "success", "run_attempt": 2,
                "repository": {"full_name": REPO}, "head_repository": {"full_name": REPO}}

    def test_exact_run(self):
        self.assertEqual(validate_run("ci", 123, self.fixture(), "a" * 40)["attempt"], 2)

    def test_reject_stale_wrong_and_incomplete(self):
        for key, value in (("id", 321), ("head_sha", "b" * 40), ("conclusion", "failure"),
                           ("status", "in_progress"), ("event", "pull_request"),
                           ("head_branch", "research"), ("workflow_id", 1),
                           ("path", ".github/workflows/other.yml"),
                           ("repository", {"full_name": "other/repo"}),
                           ("head_repository", None), ("run_attempt", 0)):
            with self.subTest(key=key):
                row = copy.deepcopy(self.fixture())
                row[key] = value
                with self.assertRaises(ValueError):
                    validate_run("ci", 123, row, "a" * 40)

    def test_remote_main_and_tag_absence(self):
        main = "a"*40 + "\trefs/heads/main\n"
        self.assertEqual(validate_remote_refs(main, "a"*40, "0.7.1")["tag_state"], "ABSENT")
        for raw in ("", "b"*40 + "\trefs/heads/main\n", main + "a"*40 + "\trefs/tags/v0.7.1\n",
                    main + "b"*40 + "\trefs/tags/v0.7.1\n",
                    main + "a"*40 + "\trefs/tags/v0.7.1^{}\n", main+main, "invalid"):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    validate_remote_refs(raw, "a"*40, "0.7.1")

    def test_identity(self):
        validate_identity("a" * 40, "0.7.1")
        for sha, version in (("a" * 7, "0.7.1"), ("a" * 40, "0.7.1-dev"),
                             ("a" * 40, "v0.7.1"), ("a" * 40, "0.07.1")):
            with self.assertRaises(ValueError):
                validate_identity(sha, version)


if __name__ == "__main__":
    unittest.main()
