"""#18/#23 — paridad de versión y de commit del backend, y fuente oficial visible."""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import check_backend_parity as parity  # noqa: E402
import nowcast_backend as backend  # noqa: E402
import portinatx_degen as d  # noqa: E402

SR = d.SourceResult


class BackendParity(unittest.TestCase):
    def test_repository_declares_the_version_the_backend_code_serves(self):
        self.assertEqual(backend.VERSION, parity.expected_version())

    def test_mismatch_fails_and_says_what_to_do(self):
        ok, msg = parity.compare({"status": "ok", "version": "0.5.0"}, "0.6.0")
        self.assertFalse(ok)
        self.assertIn("redespliega", msg)

    def test_match_passes(self):
        self.assertTrue(parity.compare({"version": "0.6.0"}, "0.6.0")[0])

    def test_unreachable_or_versionless_backend_fails(self):
        from unittest import mock
        with mock.patch.object(parity, "fetch_health", side_effect=RuntimeError("backend sin respuesta")):
            self.assertEqual(parity.main(["--backend", "https://example.invalid"]), 1)
        self.assertFalse(parity.compare({}, "0.6.0")[0])


def _git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           "-c", "commit.gpgsign=false", *args],
                          cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


@unittest.skipUnless(shutil.which("git"), "git no disponible")
class CommitParity(unittest.TestCase):
    """Historial sintético sin red: c1 y c2 tocan el backend; c3 solo documentación."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = cls.root = Path(cls.tmp.name)
        _git(root, "init", "-q")
        (root / "src").mkdir()
        (root / "docs").mkdir()
        cls.c = []
        for i, path in enumerate(["src/nowcast.py", "src/pirineo_orografia.json", "docs/nota.md"]):
            (root / path).write_text(str(i), encoding="utf-8")
            _git(root, "add", path)
            _git(root, "commit", "-q", "-m", f"c{i + 1}")
            cls.c.append(_git(root, "rev-parse", "HEAD"))
        cls.last = parity.last_backend_change(root)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check(self, commit):
        return parity.compare_commit({"version": "0.6.0", "commit": commit}, self.last, self.root)

    def test_last_change_ignores_non_backend_paths(self):
        self.assertEqual(self.last, self.c[1])

    def test_reference_version_is_not_read_from_newer_checkout(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _git(root, "init", "-q")
            status = root / "RELEASE_STATUS.json"
            status.write_text(json.dumps({"components": {"public_api": "old"}}))
            _git(root, "add", status.name)
            _git(root, "commit", "-q", "-m", "base")
            base = _git(root, "rev-parse", "HEAD")
            status.write_text(json.dumps({"components": {"public_api": "new"}}))
            _git(root, "add", status.name)
            _git(root, "commit", "-q", "-m", "candidate")
            self.assertEqual(parity.expected_version(root, ref=base), "old")
            self.assertEqual(parity.expected_version(root), "new")
            with self.assertRaises(ValueError):
                parity.expected_version(root, ref="f"*40)

    def test_same_commit_passes(self):
        self.assertTrue(self.check(self.c[1])[0])

    def test_later_commit_passes(self):
        self.assertTrue(self.check(self.c[2])[0])

    def test_earlier_commit_fails_as_behind(self):
        ok, msg = self.check(self.c[0])
        self.assertFalse(ok)
        self.assertIn("por detrás", msg)
        self.assertIn("redespliega Render", msg)

    def test_missing_or_invalid_commit_fails_as_unknown(self):
        for commit in (None, "", "--all", "no-es-un-hash"):
            ok, msg = self.check(commit)
            self.assertFalse(ok)
            self.assertIn("commit desconocido", msg)
            self.assertIn("redespliega Render", msg)
        ok, msg = parity.compare_commit({"version": "0.6.0"}, self.last, self.root)
        self.assertFalse(ok)
        self.assertIn("commit desconocido", msg)

    def test_commit_outside_history_is_not_verifiable(self):
        ok, msg = self.check("f" * 40)
        self.assertFalse(ok)
        self.assertIn("NO VERIFICABLE", msg)

    def test_main_requires_both_version_and_commit(self):
        def run(health):
            with mock.patch.object(parity, "fetch_health", return_value=health), \
                    mock.patch.object(parity, "ROOT", self.root), \
                    mock.patch.object(parity, "expected_version", return_value="0.6.0"), \
                    mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}):
                with contextlib.redirect_stdout(io.StringIO()):
                    return parity.main(["--backend", "https://example.invalid"])
        self.assertEqual(run({"version": "0.6.0", "commit": self.c[2]}), 0)
        self.assertEqual(run({"version": "0.5.0", "commit": self.c[2]}), 1)
        self.assertEqual(run({"version": "0.6.0", "commit": self.c[0]}), 1)
        self.assertEqual(run({"version": "0.6.0"}), 1)


class HealthEndpoint(unittest.TestCase):
    def test_reports_render_commit_and_nothing_else_from_the_environment(self):
        sha = "535c1e4e8abdf3b33fdc8b9111d7055dbe1a6c35"
        env = {"RENDER_GIT_COMMIT": sha, "RENDER_SECRET_PROBE": "no-debe-salir", "AEMET_API_KEY": "no-debe-salir"}
        with mock.patch.dict(os.environ, env):
            h = backend.health()
        self.assertEqual(set(h), {"status", "version", "commit", "storage"})
        self.assertEqual(h["commit"], sha)
        self.assertEqual(h["version"], backend.VERSION)
        self.assertNotIn("no-debe-salir", repr(h))

    def test_missing_or_malformed_commit_is_null_never_invented(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("RENDER_GIT_COMMIT", None)
            self.assertIsNone(backend.health()["commit"])
        with mock.patch.dict(os.environ, {"RENDER_GIT_COMMIT": "main; rm -rf /"}):
            self.assertIsNone(backend.health()["commit"])


class OfficialSource(unittest.TestCase):
    def test_labels(self):
        ok, nokey = SR("aemet_cap", "ok"), SR("aemet_cap", "sin_clave")
        ma, ma_err = SR("meteoalarm", "ok"), SR("meteoalarm", "error")
        self.assertEqual(d.official_source_label(ok, ma)["fuente_oficial"], "AEMET_CAP+METEOALARM")
        only = d.official_source_label(nokey, ma)
        self.assertEqual(only["fuente_oficial"], "SOLO_METEOALARM")
        self.assertIn("sin_clave", only["fuente_oficial_nota"])
        self.assertEqual(d.official_source_label(nokey, ma_err)["fuente_oficial"], "NINGUNA")
        self.assertEqual(d.official_source_label(None, None)["fuente_oficial"], "NINGUNA")

    def test_public_projection_keeps_the_official_source(self):
        core = {"issued": "2026-11-11T10:00:00+00:00",
                "official": {"level_now": "quiet", "verificado": True, "fuente_oficial": "SOLO_METEOALARM",
                             "fuente_oficial_nota": "eje oficial solo con MeteoAlarm", "all": []}}
        out = backend._public_view("portinatx", "core", core)["official"]
        self.assertEqual(out["fuente_oficial"], "SOLO_METEOALARM")


if __name__ == "__main__":
    unittest.main()
