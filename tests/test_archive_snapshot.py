"""DATA-PERSIST: empaquetado de instantáneas (sin red: el descargador se sustituye)."""
import gzip
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import archive_snapshot as a  # noqa: E402

NIVO = ("num_massif;dat;altitude;exposition;pente;neigetot;equivalent_eau;ecoulement\n"
        "71;20260301;2100;-1;0;64;244;1\n71;20260301;2100;0;20;60;230;1\n"
        "1;20260301;2100;-1;0;10;30;0\n74;20260302;2100;-1;0;169;635;0\n")


def fake_getter(fail=()):
    def get(url):
        if any(f in url for f in fail):
            raise OSError("caída")
        if "NIVO" in url:
            return gzip.compress(NIVO.encode())
        value = {"issued": "2026-11-29T12:00:00+00:00", "url": url}
        if "/portinatx/api/" in url and url.rsplit("/", 1)[-1].removesuffix(".json") in a.AFFECTED:
            value["portus_policy"] = "SUSPENDED_PENDING_PERMISSION"
        return json.dumps(value).encode()
    return get


class Snapshot(unittest.TestCase):
    now = datetime(2026, 11, 29, 18, 5, tzinfo=timezone.utc)

    def test_snapshot_dir_is_utc_dated(self):
        self.assertEqual(a.snapshot_dir("R", self.now).as_posix(), "R/2026/11/29/1805Z")

    def test_gzip_is_deterministic(self):
        self.assertEqual(a.sha256(a.gz(b"x" * 100)), a.sha256(a.gz(b"x" * 100)))

    def test_nivo_extract_keeps_massifs_flat_only(self):
        data, last = a.nivo_extract(gzip.compress(NIVO.encode()))
        lines = data.decode().strip().splitlines()
        self.assertEqual(len(lines), 3)                      # cabecera + 71 llano + 74 llano
        self.assertTrue(all(";-1;" in ln for ln in lines[1:]))
        self.assertEqual(last, "20260302")

    def test_missing_parts_are_recorded_not_zeroed(self):
        files, meta = a.collect("https://x/", True, self.now, fake_getter(fail=("pirineo/api/grid",)))
        self.assertIsNone(files["pirineo/grid.json.gz"])
        m = a.build_manifest(files, self.now, None, meta)
        self.assertEqual(m["ficheros"]["pirineo/grid.json.gz"], {"estado": "AUSENTE"})
        self.assertIn("pirineo/grid.json.gz: OSError", meta["errores"])
        self.assertEqual(meta["emision"]["portinatx"], "2026-11-29T12:00:00+00:00")

    def test_archive_never_copies_old_portus_series(self):
        def getter(url):
            if url.endswith("/portinatx/api/mar.json"):
                return json.dumps({"boyas": {"old": [{"hm0": 2}]}}).encode()
            return fake_getter()(url)
        files, meta = a.collect("https://x/", False, self.now, getter)
        self.assertIsNone(files["portinatx/mar.json.gz"])
        self.assertIn("portinatx/mar.json.gz: ValueError", meta["errores"])
        self.assertIsNotNone(files["portinatx/radar.json.gz"])

    def test_manifests_are_chained(self):
        with tempfile.TemporaryDirectory() as root:
            files, meta = a.collect("https://x/", False, self.now, fake_getter())
            d1, m1 = a.write_snapshot(root, files, meta, self.now)
            self.assertIsNone(m1["manifiesto_anterior_sha256"])
            later = self.now + timedelta(hours=6)
            d2, m2 = a.write_snapshot(root, files, meta, later)
            self.assertEqual(m2["manifiesto_anterior_sha256"], a.sha256((d1 / a.MANIFEST).read_bytes()))
            raw = (d2 / "portinatx/core.json.gz").read_bytes()
            self.assertEqual(m2["ficheros"]["portinatx/core.json.gz"]["sha256"], a.sha256(raw))

    def test_existing_snapshot_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as root:
            files, meta = a.collect("https://x/", False, self.now, fake_getter())
            a.write_snapshot(root, files, meta, self.now)
            with self.assertRaises(FileExistsError):
                a.write_snapshot(root, files, meta, self.now)


if __name__ == "__main__":
    unittest.main()
