"""#258: la lista SHA-256 se genera en cada edición y no se versiona."""
import subprocess
import sys
import tempfile
import json
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import integrity  # noqa: E402


class GeneratedManifest(unittest.TestCase):
    def test_list_is_deterministic_and_covers_tracked_sources(self):
        a, b = integrity.manifest_text(), integrity.manifest_text()
        self.assertEqual(a, b)
        names = [line.split("  ", 1)[1] for line in a.splitlines()]
        self.assertEqual(names, sorted(names))
        for must in ("scripts/integrity.py", "README.md", ".github/workflows/deploy.yml"):
            self.assertIn(must, names)
        self.assertNotIn("SHA256SUMS.txt", names)
        tracked = set(subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True).stdout.split("\0"))
        self.assertTrue(set(names) <= tracked, "solo archivos versionados")

    def test_emit_writes_the_same_list(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "site" / "SHA256SUMS.txt"
            self.assertEqual(integrity.main(["--emit", str(out)]), 0)
            self.assertEqual(out.read_text(encoding="utf-8"), integrity.manifest_text())
            meta = json.loads((out.parent / "SHA256SUMS.source.json").read_text())
            self.assertEqual(meta["entries"], len(integrity.manifest_text().splitlines()))
            self.assertTrue(meta["commit"])

    def test_require_clean_fails_if_the_build_changed_sources(self):
        with tempfile.TemporaryDirectory() as td, \
             mock.patch.object(integrity, "dirty_sources", return_value=["src/x.py"]):
            self.assertEqual(integrity.main(["--emit", str(Path(td) / "S.txt"), "--require-clean"]), 1)
            self.assertFalse((Path(td) / "S.txt").exists())

    def test_secret_like_tracked_files_fail_the_gate(self):
        self.assertEqual(integrity.secret_like(["docs/a.md", "src/prod.env", "x/server.key", "y/config.env"]),
                         ["src/prod.env", "x/server.key", "y/config.env"])
        with mock.patch.object(integrity, "manifest_text", return_value="a" * 64 + "  src/prod.env\n"):
            self.assertEqual(integrity.main(["--check"]), 1)

    def test_manifest_is_not_committed_and_is_ignored(self):
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch", "SHA256SUMS.txt"], cwd=ROOT,
                                 capture_output=True, text=True)
        self.assertNotEqual(tracked.returncode, 0, "SHA256SUMS.txt no debe versionarse (#258)")
        ignored = subprocess.run(["git", "check-ignore", "-q", "SHA256SUMS.txt"], cwd=ROOT)
        self.assertEqual(ignored.returncode, 0)

    def test_check_passes_without_a_committed_manifest(self):
        self.assertEqual(integrity.main(["--check"]), 0)

    def test_deploy_publishes_the_list(self):
        wf = (ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
        self.assertIn("python scripts/integrity.py --emit site/SHA256SUMS.txt --require-clean", wf)
        self.assertIn("test -s site/SHA256SUMS.source.json", wf)
        self.assertIn("test -s site/SHA256SUMS.txt", wf)

    def test_problems_are_still_explained_for_older_branches(self):
        good = "a" * 64 + "  x.py\n"
        self.assertEqual(integrity.manifest_problems(good + good, good), ["duplicate: x.py"])
        self.assertIn("changed: x.py", integrity.manifest_problems("b" * 64 + "  x.py\n", good))


if __name__ == "__main__":
    unittest.main()
