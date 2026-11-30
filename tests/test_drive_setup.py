"""Procedimiento único de Google Drive: sin red, sin navegador y sin gh reales."""
import argparse
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import drive_setup as ds  # noqa: E402
from test_archive_store import FakeDrive  # noqa: E402


class FakeGh:
    def __init__(self, conclusion="success"):
        self.calls, self.stdin, self.conclusion, self.dispatched = [], [], conclusion, False

    def __call__(self, cmd, input=None, capture_output=True, text=True):
        self.calls.append(cmd)
        self.stdin.append(input)
        out = ""
        if cmd[1:3] == ["workflow", "run"]:
            self.dispatched = True
        elif cmd[1:3] == ["run", "list"] and "--jq" in cmd:
            out = "100"
        elif cmd[1:3] == ["run", "list"]:
            out = json.dumps([{"databaseId": 101 if self.dispatched else 100, "status": "completed",
                               "conclusion": self.conclusion}])
        return type("R", (), {"returncode": 0, "stdout": out, "stderr": ""})()


class Setup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = Path(self.tmp.name)
        self.client = self.t / "client.json"
        self.client.write_text(json.dumps({"installed": {"client_id": "cid", "client_secret": "SECRETO-CLIENTE"}}))
        os.environ.pop("GDRIVE_FOLDER_ID", None)
        self.drive = FakeDrive()
        self.store = lambda env: ds.st.GDriveStore(env={**env, "GDRIVE_CLIENT_ID": "cid", "GDRIVE_CLIENT_SECRET": "sec",
                                                         "GDRIVE_REFRESH_TOKEN": "rt"},
                                                    http=self.drive, state_dir=self.t / "ses", sleep=lambda s: None)

    def args(self, **kw):
        return argparse.Namespace(cliente=str(self.client), repo="o/r", sin_github=False, activar_archivo=False,
                                  activar_captura=False, **kw)

    def run_activar(self, gh, **kw):
        return ds.activar(self.args(**kw), auth=lambda env: "TOKEN-RT", make_store=self.store, run=gh,
                          sleep=lambda s: None, env_file=self.t / "gdrive.env")

    def test_rejects_web_client(self):
        bad = self.t / "web.json"
        bad.write_text(json.dumps({"web": {"client_id": "x", "client_secret": "y"}}))
        with self.assertRaises(SystemExit):
            ds.read_client(bad)

    def test_full_flow_without_activation_and_secrets_never_in_argv(self):
        gh = FakeGh()
        self.assertEqual(self.run_activar(gh), 0)
        argv = " ".join(" ".join(c) for c in gh.calls)
        self.assertNotIn("SECRETO-CLIENTE", argv)
        self.assertNotIn("TOKEN-RT", argv)
        self.assertIn("SECRETO-CLIENTE", gh.stdin)                         # por stdin
        self.assertFalse(any(c[1:3] == ["variable", "set"] for c in gh.calls))   # nada activado
        env = self.t / "gdrive.env"
        self.assertEqual(stat.S_IMODE(env.stat().st_mode), 0o600)
        self.assertTrue(any(f.get("name", "").endswith(".json") for f in self.drive.files.values()))  # prueba local

    def test_activation_only_after_github_test_passes(self):
        gh = FakeGh(conclusion="failure")
        with self.assertRaises(SystemExit):
            self.run_activar(gh, )
        self.assertFalse(any(c[1:3] == ["variable", "set"] for c in gh.calls))
        gh = FakeGh(conclusion="failure")
        a = self.args()
        a.activar_archivo = True
        with self.assertRaises(SystemExit):
            ds.activar(a, auth=lambda env: "rt", make_store=self.store, run=gh, sleep=lambda s: None,
                       env_file=self.t / "e.env")
        self.assertFalse(any(c[1:3] == ["variable", "set"] for c in gh.calls))
        gh = FakeGh()
        a.activar_archivo, a.activar_captura = True, True
        ds.activar(a, auth=lambda env: "rt", make_store=self.store, run=gh, sleep=lambda s: None, env_file=self.t / "e.env")
        sets = [c[3] for c in gh.calls if c[1:3] == ["variable", "set"]]
        self.assertEqual(sets, ["GDRIVE_ARCHIVE", "NWP_CAPTURE"])

    def test_sin_github_touches_no_gh(self):
        gh = FakeGh()
        a = self.args()
        a.sin_github = True
        ds.activar(a, auth=lambda env: "rt", make_store=self.store, run=gh, sleep=lambda s: None, env_file=self.t / "e.env")
        self.assertEqual(gh.calls, [])

    def test_captura_requires_archivo(self):
        with self.assertRaises(SystemExit):
            ds.main(["activar", "--cliente", str(self.client), "--activar-captura"])


if __name__ == "__main__":
    unittest.main()
