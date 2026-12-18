"""#259 H04: copia permanente verificada de los artefactos ALP fijados por run-id."""
import hashlib
import json
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import alp_seed_preserve as s  # noqa: E402


class FakeGh:
    """Sustituye a `gh`: sirve bytes por id de artefacto y simula la Release."""
    def __init__(self, blobs, release=None):
        self.blobs, self.release, self.calls = blobs, release, []
        self.view_error = "release not found"

    def __call__(self, cmd, check=False, stdout=None, capture_output=False, text=False):
        self.calls.append(cmd)
        class R:
            returncode = 0
        if cmd[1] == "api":
            stdout.write(self.blobs[int(cmd[2].split("/")[-2])])
        elif cmd[1:3] == ["release", "view"]:
            R.returncode = 0 if self.release is not None else 1
            R.stderr = "" if self.release is not None else self.view_error
        elif cmd[1:3] == ["release", "create"]:
            self.release = {Path(p).name: Path(p).read_bytes() for p in cmd if p.startswith("/")}
        elif cmd[1:3] == ["release", "download"]:
            folder = Path(cmd[cmd.index("--dir") + 1])
            for name, data in self.release.items():
                (folder / name).write_bytes(data)
        return R


def doc_for(blobs):
    return {"schema": 1, "release_tag": "archivo-alp-semillas-test",
            "artifacts": [{"run_id": 1, "artifact_id": i, "name": f"alp-x{i}", "size_bytes": len(b),
                           "sha256": hashlib.sha256(b).hexdigest(), "expires_at": "2027-01-16"} for i, b in blobs.items()]}


class Preserve(unittest.TestCase):
    def test_manifest_covers_every_pinned_alp_run_id(self):
        doc = s.load()
        self.assertEqual(s.pinned_alp_runs() - {r["run_id"] for r in doc["artifacts"]}, set())
        self.assertEqual(s.main(["check"]), 0)

    def test_download_publish_restore_round_trip(self):
        blobs = {11: b"zip-a", 12: b"zip-b"}
        doc, gh = doc_for(blobs), FakeGh(blobs)
        with tempfile.TemporaryDirectory() as td:
            seeds, back = Path(td) / "seeds", Path(td) / "restore"
            s.download(doc, seeds, "o/r", run=gh)
            self.assertEqual(s.publish(doc, seeds, "o/r", "abc", run=gh), "created")
            self.assertIn("SHA256SUMS.txt", gh.release)
            self.assertEqual(json.loads(gh.release["alp-semillas-manifest.json"])["release_tag"], doc["release_tag"])
            s.restore(doc, back, "o/r", run=gh)

    def test_wrong_digest_fails_before_publishing(self):
        blobs = {11: b"zip-a"}
        doc = doc_for(blobs)
        gh = FakeGh({11: b"tampered"})
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(SystemExit):
                s.download(doc, Path(td) / "seeds", "o/r", run=gh)
        self.assertFalse(any(c[1:3] == ["release", "create"] for c in gh.calls))

    def test_existing_release_is_never_overwritten(self):
        blobs = {11: b"zip-a"}
        gh = FakeGh(blobs, release={"x": b""})
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(s.publish(doc_for(blobs), Path(td), "o/r", "abc", run=gh), "exists")
        self.assertFalse(any(c[1:3] == ["release", "create"] for c in gh.calls))

    def test_corrupted_release_fails_restore(self):
        blobs = {11: b"zip-a"}
        doc = doc_for(blobs)
        gh = FakeGh(blobs, release={s.asset_name(doc["artifacts"][0]): b"bad"})
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(SystemExit):
                s.restore(doc, Path(td) / "r", "o/r", run=gh)

    def test_check_compares_run_and_artifact_name(self):
        pairs = s.pinned_alp_pairs()
        self.assertTrue(pairs and all(isinstance(r, int) and n.startswith("alp-") for r, n in pairs))
        doc = s.load()
        self.assertEqual(pairs - {(r["run_id"], r["name"]) for r in doc["artifacts"]}, set())

    def test_check_fails_when_a_pinned_artifact_has_no_copy(self):
        with tempfile.TemporaryDirectory() as td:
            wf = Path(td) / "alp-x.yml"
            wf.write_text("    - uses: actions/download-artifact@v4\n      with:\n        name: alp-nuevo\n        run-id: 123\n", encoding="utf-8")
            self.assertEqual(s.pinned_alp_pairs(Path(td)), {(123, "alp-nuevo")})
            orig = s.WORKFLOWS
            s.WORKFLOWS = Path(td)
            try:
                with unittest.mock.patch.object(s, "pinned_alp_pairs", lambda w=None: {(123, "alp-nuevo")}), \
                     unittest.mock.patch.object(s, "pinned_alp_runs", lambda w=None: {123}):
                    self.assertEqual(s.main(["check"]), 1)
            finally:
                s.WORKFLOWS = orig

    def test_unclear_release_lookup_stops_instead_of_creating(self):
        blobs = {11: b"zip-a"}
        gh = FakeGh(blobs)
        gh.view_error = "HTTP 503: Service Unavailable"
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(SystemExit):
                s.publish(doc_for(blobs), Path(td), "o/r", "abc", run=gh)
        self.assertFalse(any(c[1:3] == ["release", "create"] for c in gh.calls))

    def test_restore_refuses_an_existing_directory(self):
        blobs = {11: b"zip-a"}
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(FileExistsError):
                s.restore(doc_for(blobs), Path(td), "o/r", run=FakeGh(blobs, release={}))

    def test_alp_workflows_no_longer_depend_on_expiring_artifacts(self):
        for wf in (ROOT / ".github/workflows").glob("alp-*.yml"):
            text = wf.read_text(encoding="utf-8")
            self.assertNotIn("actions/download-artifact", text, wf.name)
            self.assertNotRegex(text, r"run-id:\s*[0-9]+", wf.name)
            self.assertNotRegex(text, r"actions/artifacts/[0-9]+/zip", wf.name)
        self.assertEqual(len(s.pinned_alp_pairs()), 15)
        self.assertEqual(s.pinned_alp_artifact_ids(), {17089773516})

    @staticmethod
    def _release(name, blob):
        def get(url, accept=None):
            if url.endswith("/releases/tags/archivo-alp-semillas-test"):
                return json.dumps({"assets": [{"id": 99, "name": name}]}).encode()
            if url.endswith("/releases/assets/99"):
                return blob
            raise AssertionError(url)
        return get

    @staticmethod
    def _zip(entries):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for k, v in entries.items():
                z.writestr(k, v)
        return buf.getvalue()

    def test_fetch_extracts_like_download_artifact_and_keeps_zip_intact(self):
        blob = self._zip({"a.json": "{}", "sub/b.txt": "x"})
        doc = doc_for({7: blob})
        row = doc["artifacts"][0]
        get = self._release(s.asset_name(row), blob)
        with tempfile.TemporaryDirectory() as td:
            out = s.fetch(doc, row, "o/r", path=Path(td) / "seed", get=get)
            self.assertEqual((out / "sub/b.txt").read_text(), "x")
            z = s.fetch(doc, row, "o/r", zip_out=Path(td) / "seed/orig.zip", get=get)
            self.assertEqual(z.read_bytes(), blob)

    def test_fetch_rejects_a_tampered_asset_unsafe_paths_and_missing_seed(self):
        evil = self._zip({"../evil.txt": "x"})
        doc = doc_for({7: evil})
        row = doc["artifacts"][0]
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(SystemExit):
                s.fetch(doc, row, "o/r", path=Path(td) / "a", get=self._release(s.asset_name(row), b"tampered"))
            with self.assertRaises(SystemExit):
                s.fetch(doc, row, "o/r", path=Path(td) / "b", get=self._release(s.asset_name(row), evil))
            self.assertFalse((Path(td) / "evil.txt").exists())
            with self.assertRaises(SystemExit):
                s.fetch(doc, row, "o/r", path=Path(td) / "c", get=self._release("otra.zip", evil))
            with self.assertRaises(SystemExit):
                s.fetch(doc, row, "o/r; rm -rf", path=Path(td) / "d", get=self._release(s.asset_name(row), evil))

    def test_workflow_is_manual_and_main_only(self):
        wf = (ROOT / ".github/workflows/alp-seed-preserve.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch", wf)
        self.assertNotIn("pull_request", wf.split("jobs:")[0].replace("never from pull_request", ""))
        self.assertIn("if: github.ref == 'refs/heads/main'", wf)
        top, job = wf.split("jobs:")
        self.assertIn("permissions:\n  contents: read", top)
        self.assertIn("contents: write", job)
        self.assertIn("actions: read", job)
        self.assertNotIn("${{ inputs", wf)


if __name__ == "__main__":
    unittest.main()
