import hashlib
import io
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import regional_grid_archive_originals as archive  # noqa: E402
import regional_grid_restore_originals as r  # noqa: E402

FLOWS = {p.name: p.read_text(encoding="utf-8") for p in (ROOT/".github/workflows").glob("regional-grid-*.yml")}
READ = re.compile(r"uses: actions/download-artifact@\S+\n +with:\n +name: (\S+)\n +run-id: (.+)\n")


class Store:
    def __init__(self, files):
        self.files = files

    def stat(self, path):
        raw = self.files.get(path)
        return None if raw is None else {"size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}

    def get(self, path):
        return self.files[path]


def zipped(members):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in members.items():
            z.writestr(name, text)
    return out.getvalue()


class RestoreTests(unittest.TestCase):
    def pinned(self, raw):
        return mock.patch.dict(archive.PINS, {1: (2, len(raw), hashlib.sha256(raw).hexdigest(), "x", "2027-01-02")}), mock.patch.dict(r.BY_NAME, {"x": 1})

    def test_verified_original_is_extracted_as_the_artifact_was(self):
        raw = zipped({"a.json": "1", "sub/b.json": "2"})
        pins, names = self.pinned(raw)
        with pins, names, tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"out"
            receipt = r.restore(Store({archive.path_for(1): raw}), "x", out)
            self.assertEqual((out/"sub/b.json").read_text(), "2")
            self.assertEqual((receipt["members"], receipt["original_run_id"], receipt["source"]), (2, 2, "private_drive_archive"))

    def test_changed_missing_or_unsafe_originals_write_nothing(self):
        raw, unsafe = zipped({"a.json": "1"}), zipped({"../a.json": "1"})
        for pinned, stored in ((raw, {}), (raw, {0: raw[:-1]+b"x"}), (unsafe, {0: unsafe})):
            pins, names = self.pinned(pinned)
            with pins, names, tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)/"out"
                with self.assertRaises((ValueError, FileNotFoundError)):
                    r.restore(Store({archive.path_for(1): v for v in stored.values()}), "x", out)
                self.assertFalse(out.exists())

    def test_only_a_manual_run_of_main(self):
        good = {"GITHUB_REPOSITORY": "bionic0x/meteoportinatx", "GITHUB_REF": "refs/heads/main", "GITHUB_EVENT_NAME": "workflow_dispatch"}
        for key, value in (("GITHUB_REF", "refs/heads/otra"), ("GITHUB_EVENT_NAME", "pull_request"), ("GITHUB_REPOSITORY", "a/b")):
            with mock.patch.dict("os.environ", {**good, key: value}), mock.patch.object(sys, "argv", ["x", "--name", "regional-sma-evidence", "--out", "/nope"]):
                with self.assertRaises(PermissionError):
                    r.main()

    def test_every_replay_reads_an_original_that_can_be_restored(self):
        found = 0
        for flow, text in FLOWS.items():
            for name, run in READ.findall(text):
                fixed = re.search(r"\d{11}", run)
                if not fixed:
                    continue
                found += 1
                self.assertEqual(archive.PINS[r.BY_NAME[name]][0], int(fixed[0]), flow)
                if flow != "regional-grid-audit.yml":  # su entrada manual capture_run_id ya admite otra ejecución
                    self.assertEqual(run, "${{ inputs.source_run_id || '"+fixed[0]+"' }}", flow)
                    self.assertIn("      source_run_id:", text)
        self.assertEqual(found, 37)

    def test_drive_credentials_stay_in_one_guarded_workflow(self):
        text = FLOWS["regional-grid-restore-originals.yml"]
        self.assertIn("github.ref == 'refs/heads/main'", text)
        self.assertNotIn("pull_request", text)
        for flow, body in FLOWS.items():
            if READ.search(body):
                self.assertNotIn("GDRIVE_", body, flow)

    def test_default_list_covers_every_replay_that_loses_an_original_first(self):
        first = {row[3] for row in archive.PINS.values() if row[4] == "2027-01-02"}
        needed = set(first)
        for flow, text in FLOWS.items():
            names = {name for name, run in READ.findall(text) if re.search(r"\d{11}", run)}
            if names & first:
                needed |= names
        default = set(re.findall(r'"(regional-[a-z0-9-]+)"', FLOWS["regional-grid-restore-originals.yml"]))
        self.assertEqual(default, needed)

    def test_the_only_replay_that_runs_on_pull_requests_does_not_depend_on_an_artifact(self):
        for flow, text in FLOWS.items():
            if re.search(r"^  (pull_request|schedule):", text, re.M):
                self.assertIsNone(READ.search(text), flow)
        run, size, digest, _, _ = archive.PINS[r.BY_NAME["regional-terrain-solar"]]
        raw = (ROOT/"docs/datos/geo-obs/recibos-congelados/17311445270.zip").read_bytes()
        self.assertEqual((len(raw), hashlib.sha256(raw).hexdigest()), (size, digest))
        self.assertIn(digest, FLOWS["regional-grid-solar-replay.yml"])


if __name__ == "__main__":
    unittest.main()
