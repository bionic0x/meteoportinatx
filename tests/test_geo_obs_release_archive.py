import contextlib
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import geo_obs_release_archive as g  # noqa: E402

GH = ROOT/"scripts/archivo_gh/gh"
loader = importlib.machinery.SourceFileLoader("archivo_gh", str(GH))
shim = importlib.util.module_from_spec(importlib.util.spec_from_loader("archivo_gh", loader))
loader.exec_module(shim)
API = "repos/bionic0x/meteoportinatx/actions/artifacts/"


def zipped(members):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return out.getvalue()


def row_for(raw):
    return {"artifact_id": 17000000001, "run_id": 5, "name": "x", "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


class ArchiveTests(unittest.TestCase):
    def test_manifest(self):
        doc = g.load()
        self.assertEqual((len(doc["artifacts"]), doc["release_tag"]), (34, "archivo-geo-obs-2027-01"))
        ids = {r["artifact_id"] for r in doc["artifacts"]}
        self.assertTrue(all(r["artifact_id"] in ids and r["reason"] for r in doc["reviewed_alerts"]))
        self.assertLessEqual(set(doc["contains_meteocat_readings"]), ids)
        self.assertTrue(any("Meteocat" in line for line in doc["attribution"]))

    def test_private_data_is_found_even_in_an_inner_zip(self):
        cases = {"credencial": "ghp_"+"a"*36, "clave": '{"client_secret": "abcdefgh123"}', "enlace firmado": "https://x/y?sig=abcdefgh%3D1",
                 "correo": "contacto: alguien@example.com", "Drive": '{"folder_id": "abc"}', "ruta personal": "/home/alguien/datos",
                 "nombre de persona": "<caaml:observer><caaml:name>Alguien Inventado</caaml:name></caaml:observer>"}
        for kind, text in cases.items():
            alerts = g.scan(zipped({"a.json": "{}", "b.zip": zipped({"c.json": text})}))[0]
            self.assertIn((kind, "b.zip!c.json"), alerts)
        self.assertEqual(g.scan(zipped({"a.json": '{"sha256": "ab", "url": "https://data.ecmwf.int/f?step=3"}', "r": "/home/runner/work"}))[0], [])

    def test_details_never_show_the_private_value(self):
        self.assertEqual(g.masked("correo", b"de alguien@example.com"), ["example.com"])
        url = b'"https://s3.example.org/a?X-Amz-Date=20261221T000000Z&X-Amz-Expires=3600&X-Amz-Signature=abcdef0123456789"'
        text = str(g.masked("enlace firmado", url))
        self.assertIn("X-Amz-Expires=3600", text)
        self.assertNotIn("abcdef0123456789", text)
        raw = zipped({"b.zip": zipped({"c.json": "hola"})})
        self.assertEqual(g.member(raw, "b.zip!c.json"), b"hola")

    def test_hidden_text_is_read_too(self):
        secret = "ghp_"+"a"*36
        pdf = b"%PDF-1.4\nstream\n"+zlib.compress(secret.encode())+b"\nendstream"
        for name, data in (("a.txt", ("correo alguien@ejemplo.de "+secret).encode("utf-16")), ("a.pdf", pdf), ("a.index", secret.encode())):
            self.assertIn(("credencial", name), g.scan(zipped({name: data}))[0])
        self.assertIn(("ruta personal", "a"), g.scan(zipped({"a": "C:\\Users\\alguien"}))[0])

    def test_reviewing_an_inner_zip_covers_only_that_kind_and_that_zip(self):
        doc = {"reviewed_alerts": [{"artifact_id": 1, "kind": "nombre de persona", "member": "p.zip", "reason": "x"}]}
        other = [(1, "correo", "p.zip!a"), (1, "nombre de persona", "p.zipx!a"), (2, "nombre de persona", "p.zip!a")]
        self.assertEqual(g.reviewed(doc, [(1, "nombre de persona", "p.zip!a"), *other]), other)

    def test_restore_reads_like_the_scripts_will(self):
        raw = zipped({"a": "1"})
        doc = {"release_tag": "t", "artifacts": [row_for(raw)]}
        with tempfile.TemporaryDirectory() as tmp:
            g.restore(doc, Path(tmp)/"x", lambda row, tag: raw)
            with self.assertRaises(SystemExit):
                g.restore(doc, Path(tmp)/"y", lambda row, tag: raw+b"z")

    def test_an_alert_stops_publication_until_it_is_reviewed_one_by_one(self):
        found = [(1, "correo", "a.json"), (1, "correo", "b.json")]
        doc = {"reviewed_alerts": [{"artifact_id": 1, "kind": "correo", "member": "a.json", "reason": "x"}]}
        self.assertEqual(g.reviewed(doc, found), [(1, "correo", "b.json")])
        self.assertEqual(g.reviewed({}, found), found)

    def test_publish_never_overwrites_and_carries_attribution(self):
        doc = g.load()
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(g, "release_exists", return_value=True), mock.patch.object(g, "gh") as gh:
                self.assertEqual(g.publish(doc, Path(tmp), "a/b", "sha"), "exists")
                gh.assert_not_called()
            with mock.patch.object(g, "release_exists", return_value=False), mock.patch.object(g, "gh") as gh:
                self.assertEqual(g.publish(doc, Path(tmp), "a/b", "sha"), "created")
            args = gh.call_args[0][0]
            self.assertEqual(args[:3], ["release", "create", doc["release_tag"]])
            self.assertEqual(sum(a.endswith(".zip") for a in args), 34)
            self.assertTrue(all(line in args[args.index("--notes")+1] for line in doc["attribution"]))


class ShimTests(unittest.TestCase):
    def test_only_an_exact_read_of_an_archived_artifact_is_served(self):
        aid = g.load()["artifacts"][0]["artifact_id"]
        self.assertEqual(shim.archived(["api", f"{API}{aid}/zip"])[1], True)
        self.assertEqual(shim.archived(["api", f"{API}{aid}"])[0]["artifact_id"], aid)
        for args in (["api", f"{API}17999999999/zip"], ["api", f"{API}{aid}/zip", "--method", "DELETE"], ["api", "-X", f"{API}{aid}"],
                     ["api", f"repos/otro/repo/actions/artifacts/{aid}/zip"], ["release", "list"], []):
            self.assertIsNone(shim.archived(args)[0], args)

    def test_changed_bytes_are_refused(self):
        raw = zipped({"a": "1"})

        @contextlib.contextmanager
        def opener(_request, timeout):
            yield io.BytesIO(served)
        served = raw
        self.assertEqual(shim.fetch(row_for(raw), "t", opener), raw)
        for served in (raw+b"x", raw[:-1], raw[:-1]+b"x"):
            with self.assertRaises(SystemExit):
                shim.fetch(row_for(raw), "t", opener)

    def test_github_describes_the_artifact_while_it_keeps_it(self):
        row = row_for(b"z")

        def answer(code, out, err=b""):
            return lambda *a, **k: mock.Mock(returncode=code, stdout=out, stderr=err)
        alive = json.dumps({"id": 1, "expired": False}).encode()
        self.assertEqual(shim.metadata(row, "t", "gh", answer(0, alive)), (alive, "github"))
        for gone in (answer(0, b'{"expired": true}'), answer(1, b"", b"gh: Not Found (HTTP 404)"), answer(1, b"", b"HTTP 410")):
            data, source = shim.metadata(row, "t", "gh", gone)
            doc = json.loads(data)
            self.assertEqual((source, doc["served_from"], doc["workflow_run"]["id"], doc["digest"]), ("t", "t", 5, "sha256:"+row["sha256"]))
        with mock.patch.object(shim.sys, "stderr", mock.Mock()), self.assertRaises(SystemExit):
            shim.metadata(row, "t", "gh", answer(1, b"", b"HTTP 500"))

    def test_any_other_command_reaches_the_real_gh_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp)/"gh"
            real.write_text('#!/bin/sh\necho "REAL $@"\nexit 7\n')
            real.chmod(0o755)
            env = {**os.environ, "PATH": os.pathsep.join([str(GH.parent), tmp, os.environ["PATH"]])}
            done = subprocess.run(["gh", "api", f"{API}17999999999/zip"], env=env, capture_output=True, text=True)
            self.assertEqual((done.stdout, done.returncode), (f"REAL api {API}17999999999/zip\n", 7))


class WorkflowTests(unittest.TestCase):
    def test_pull_requests_can_only_read_and_publishing_is_manual_on_main(self):
        text = (ROOT/".github/workflows/geo-obs-release-archive.yml").read_text(encoding="utf-8")
        inspect, publish = text.split("\n  publish:\n")
        self.assertNotIn("contents: write", inspect)
        self.assertIn("github.event_name == 'workflow_dispatch'", publish)
        self.assertIn("github.ref == 'refs/heads/main'", publish)


if __name__ == "__main__":
    unittest.main()
