"""DATA-PERSIST v2: backends de almacenamiento (local y Google Drive simulado; sin red ni credenciales reales)."""
import hashlib
import json
import sys
import tempfile
import unittest
import urllib.parse
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import archive_snapshot as snap  # noqa: E402
import archive_store as st  # noqa: E402
import archive_verify as ver  # noqa: E402

ENV = {"GDRIVE_CLIENT_ID": "cid", "GDRIVE_CLIENT_SECRET": "sec", "GDRIVE_REFRESH_TOKEN": "rt", "GDRIVE_FOLDER_ID": "root"}


class FakeDrive:
    """Simula lo necesario de Drive v3: OAuth, búsqueda, carpetas, subida reanudable, metadatos, descarga y cuota."""

    def __init__(self, fail_after_bytes=None, limit=10 ** 9):
        self.files, self.sessions, self.n = {}, {}, 0
        self.fail_after_bytes, self.limit, self.token_calls = fail_after_bytes, limit, 0

    def _id(self):
        self.n += 1
        return f"f{self.n}"

    def __call__(self, method, url, headers=None, body=None):
        headers = headers or {}
        u = urllib.parse.urlsplit(url)
        q = urllib.parse.parse_qs(u.query)
        if u.netloc == "oauth2.googleapis.com":
            self.token_calls += 1
            return 200, {}, json.dumps({"access_token": "at", "expires_in": 3600}).encode()
        assert headers.get("Authorization") == "Bearer at"
        if u.path == "/drive/v3/about":
            return 200, {}, json.dumps({"storageQuota": {"limit": str(self.limit), "usage": str(self.used())}}).encode()
        if u.path == "/drive/v3/files" and method == "GET":
            expr = q["q"][0]
            parent = expr.split("'")[1]
            name = expr.split("name = '")[1].split("' and")[0]
            hits = [dict(id=i, **{k: v for k, v in f.items() if k != "data"}) for i, f in self.files.items()
                    if f["parent"] == parent and f["name"] == name]
            return 200, {}, json.dumps({"files": hits}).encode()
        if u.path == "/drive/v3/files" and method == "POST":
            meta = json.loads(body)
            i = self._id()
            self.files[i] = {"name": meta["name"], "parent": meta["parents"][0], "mimeType": meta["mimeType"]}
            return 200, {}, json.dumps({"id": i}).encode()
        if u.path == "/upload/drive/v3/files" and method == "POST":
            meta = json.loads(body)
            sid = f"s{len(self.sessions) + 1}"
            self.sessions[sid] = {"meta": meta, "total": int(headers["X-Upload-Content-Length"]), "buf": b""}
            return 200, {"Location": f"https://upload.example/{sid}"}, b""
        if u.netloc == "upload.example" and method == "PUT":
            s = self.sessions[u.path.strip("/")]
            rng = headers["Content-Range"]
            if not rng.startswith("bytes */") or s["total"] == 0:
                if self.fail_after_bytes is not None and len(s["buf"]) >= self.fail_after_bytes:
                    self.fail_after_bytes = None
                    return 503, {}, b""
                s["buf"] += body
            if len(s["buf"]) < s["total"]:
                return 308, ({"Range": f"bytes=0-{len(s['buf']) - 1}"} if s["buf"] else {}), b""
            i = self._id()
            data = s["buf"]
            self.files[i] = {"name": s["meta"]["name"], "parent": s["meta"]["parents"][0], "data": data,
                             "size": str(len(data)), "sha256Checksum": hashlib.sha256(data).hexdigest()}
            return 200, {}, json.dumps({"id": i, "size": str(len(data)), "sha256Checksum": hashlib.sha256(data).hexdigest()}).encode()
        if u.path.startswith("/drive/v3/files/") and q.get("alt") == ["media"]:
            return 200, {}, self.files[u.path.rsplit("/", 1)[1]]["data"]
        raise AssertionError((method, url))

    def used(self):
        return sum(len(f.get("data", b"")) for f in self.files.values())


def make_snapshot(root):
    files = {"pirineo/core.json.gz": snap.gz(b'{"a": 1}'), "portinatx/radar.json.gz": None,
             "pirineo/extended.json.gz": snap.gz(b"x" * 300_000)}
    d, _ = snap.write_snapshot(root, files, {"emision": {}, "errores": []}, datetime(2026, 12, 1, 6, 53, tzinfo=timezone.utc))
    return str(d.relative_to(root))


class Stores(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "snapshots"
        self.snapshot = make_snapshot(self.root)

    def test_local_push_idempotent_conflict_and_restore_verifies(self):
        store = st.LocalStore(Path(self.tmp.name) / "archivo")
        r = st.push_snapshot(store, self.root, self.snapshot)
        self.assertEqual(r["ficheros"]["manifest.json"], "subido")
        self.assertNotIn("portinatx/radar.json.gz", r["ficheros"])          # AUSENTE: no se sube
        again = st.push_snapshot(store, self.root, self.snapshot)
        self.assertTrue(all(v == "omitido" for v in again["ficheros"].values()))
        with self.assertRaises(st.Conflict):
            store.put(f"snapshots/{self.snapshot}/manifest.json", b"otro")
        out = Path(self.tmp.name) / "rest"
        st.restore_snapshot(store, self.snapshot, out)
        self.assertTrue(ver.verify(out)["integro"])                          # lo restaurado pasa archive_verify

    def test_gdrive_requires_credentials_and_makes_no_request(self):
        calls = []
        with self.assertRaises(PermissionError):
            st.GDriveStore(env={}, http=lambda *a: calls.append(a))
        self.assertEqual(calls, [])

    def test_gdrive_push_verifies_and_never_overwrites(self):
        drive = FakeDrive()
        store = st.GDriveStore(env=ENV, http=drive, state_dir=Path(self.tmp.name) / "ses", sleep=lambda s: None)
        r = st.push_snapshot(store, self.root, self.snapshot, min_free_bytes=0)
        self.assertEqual(set(r["ficheros"].values()), {"subido"})
        self.assertEqual(st.push_snapshot(store, self.root, self.snapshot)["ficheros"]["manifest.json"], "omitido")
        with self.assertRaises(st.Conflict):
            store.put(f"snapshots/{self.snapshot}/pirineo/core.json.gz", b"distinto")
        out = Path(self.tmp.name) / "rest"
        st.restore_snapshot(store, self.snapshot, out)
        self.assertTrue(ver.verify(out)["integro"])
        self.assertEqual(drive.token_calls, 1)                               # token reutilizado

    def test_gdrive_resumes_interrupted_upload(self):
        old = st.CHUNK
        st.CHUNK = 256 * 1024
        self.addCleanup(setattr, st, "CHUNK", old)
        drive = FakeDrive(fail_after_bytes=256 * 1024)                       # corte tras el primer trozo
        ses = Path(self.tmp.name) / "ses"
        store = st.GDriveStore(env=ENV, http=drive, state_dir=ses, sleep=lambda s: None)
        data = bytes(range(256)) * 3000                                      # 768 000 B: tres trozos
        with self.assertRaises(RuntimeError):
            store.put("snapshots/x/big.bin", data)
        self.assertTrue(list(ses.glob("*.json")))                            # sesión guardada para reanudar
        self.assertEqual(store.put("snapshots/x/big.bin", data), "subido")
        self.assertFalse(list(ses.glob("*.json")))
        self.assertEqual(store.get("snapshots/x/big.bin"), data)

    def test_quota_blocks_push(self):
        drive = FakeDrive(limit=100)
        store = st.GDriveStore(env=ENV, http=drive, state_dir=Path(self.tmp.name) / "ses", sleep=lambda s: None)
        with self.assertRaises(RuntimeError):
            st.push_snapshot(store, self.root, self.snapshot, min_free_bytes=0)
        self.assertEqual(drive.used(), 0)

    def test_retention_is_only_a_plan(self):
        plan = st.retention_plan([("2025/01/01/0053Z", ["portinatx/radar.json.gz", "pirineo/core.json.gz"])],
                                 date(2026, 12, 1))
        self.assertEqual([p["fichero"] for p in plan], ["portinatx/radar.json.gz"])


if __name__ == "__main__":
    unittest.main()
