import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alp_radiation_preserve as p
from archive_store import LocalStore

class PreserveTests(unittest.TestCase):
    def test_h10_p4_initial_state_receipt_pin(self):
        aid, run, size = 17320528334, 50515728690, 39163
        digest = "01d3e81e5bf5189fbeaee346bc4a905de0f1903a7a2f3c167e0ebf2f126b7e1a"
        self.assertEqual(p.ARTIFACTS[aid], (run, size, digest))
        self.assertEqual(p.archive_path(aid, run, digest),
                         f"alp/runs/radiation/{run}/{aid}-{digest}.zip")

    def test_h10_p4_retention_receipt_pin(self):
        aid, run, size = 17319069104, 50512686519, 14982
        digest = "d1e55101e6d02e619b55c65b60a88146ab5f6c0b6532b1ce0aba257d5d5d5549"
        self.assertEqual(p.ARTIFACTS[aid], (run, size, digest))
        self.assertEqual(p.archive_path(aid, run, digest),
                         f"alp/runs/radiation/{run}/{aid}-{digest}.zip")

    def test_geo_obs_e1b_receipt_pin_and_restore(self):
        import io
        import zipfile
        pins = (
            (17315521949, 50501719736, 8657,
             "e6bdb5604488288b3a759d3eedc8235a4de85f4f78e09145ed8b66ebec7ec195",
             "geo/runs/geo-obs-e1b"),
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("receipt.json", "{}")
        data = buf.getvalue()
        fixture_sha = hashlib.sha256(data).hexdigest()
        for aid, run, size, digest, namespace in pins:
            with self.subTest(artifact=aid):
                self.assertEqual(p.ARTIFACTS[aid], (run, size, digest))
                self.assertEqual(p.archive_path(aid, run, digest),
                                 f"{namespace}/{run}/{aid}-{digest}.zip")
                with tempfile.TemporaryDirectory() as d, patch.dict(
                        p.ARTIFACTS, {aid: (run, len(data), fixture_sha)}):
                    store = LocalStore(Path(d) / "archive")
                    result = p.archive_one(store, aid, download=lambda _: data)
                    self.assertTrue(result["readback_verified"])
                    self.assertTrue(result["path"].startswith(namespace + "/"))
                    target = Path(d) / "restored.zip"
                    self.assertTrue(p.restore_zip(store, aid, target)["readback_verified"])
                    self.assertEqual(target.read_bytes(), data)
                    result = p.archive_one(store, aid,
                        download=lambda _: self.fail("unexpected download"))
                    self.assertEqual(result["status"], "verified_existing")

    def test_every_pinned_artifact_has_a_permanent_copy_route(self):
        """#259: an artifact ID written in code or workflows must not depend on GitHub retention."""
        import re
        root = Path(__file__).resolve().parents[1]
        elsewhere = "".join((root / "scripts" / n).read_text(encoding="utf-8") for n in (
            "security259_archive_index.tsv", "arome_original_preserve.py", "arome_thermal_preserve.py"))
        known = {str(a) for a in p.ARTIFACTS} | set(re.findall(r"\b17\d{9}\b", elsewhere))
        files = [*(root / ".github" / "workflows").glob("*.y*ml"), *(root / "scripts").glob("*.py")]
        used = {i: f.name for f in files for i in re.findall(r"(?<![0-9a-f])17\d{9}(?![0-9a-f])", f.read_text(encoding="utf-8"))}
        used.pop("17440264780", None)  # already deleted at the source on 2026-12-24: nothing left to copy
        self.assertIn("17370711646", used)  # written as ARCHIVED_ORIGINAL_17370711646
        self.assertGreater(len(used), 150)
        self.assertEqual({i: f for i, f in used.items() if i not in known}, {})

    def test_pinned_copy_needs_known_quota_and_verifies_bytes(self):
        data = b"fixture"
        aid = next(iter(p.PINNED))
        run = p.ARTIFACTS[aid][0]
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS, {aid: (run, len(data), hashlib.sha256(data).hexdigest())}):
            store = LocalStore(d)
            with patch.object(p, "check_quota", return_value=None), self.assertRaises(RuntimeError):
                p.archive_one(store, aid, download=lambda _: self.fail("no download without quota"))
            with patch.object(p, "check_quota", return_value=True):
                with self.assertRaises(ValueError):
                    p.archive_one(store, aid, download=lambda _: b"altered")
                receipt = p.archive_one(store, aid, download=lambda _: data)
            self.assertTrue(receipt["readback_verified"])
            self.assertTrue(receipt["path"].startswith(f"alp/runs/pinned/{run}/"))

    def test_roundtrip(self):
        data=b"fixture"
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS,{1:(2,len(data),hashlib.sha256(data).hexdigest())}):
            s=LocalStore(d)
            first=p.preserve(s,1,data)
            second=p.preserve(s,1,data)
            self.assertTrue(first["readback_verified"])
            self.assertEqual(second["status"],"omitido")
    def test_bad_digest(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS,{1:(2,1,"0"*64)}):
            with self.assertRaises(ValueError):
                p.preserve(LocalStore(d),1,b"x")
    def test_unknown_artifact(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(KeyError):
                p.preserve(LocalStore(d),-1,b"x")

    def test_existing_copy_never_downloads_expiring_source(self):
        data = b"fixture"
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS, {1: (2, len(data), hashlib.sha256(data).hexdigest())}):
            s = LocalStore(d)
            p.archive_one(s, 1, download=lambda _: data)
            def forbidden(_):
                raise AssertionError("expired source must not be accessed")
            result = p.archive_one(s, 1, download=forbidden)
            self.assertEqual(result["status"], "verified_existing")
            self.assertTrue(result["readback_verified"])
            s.get = lambda _: b"tampered"
            with self.assertRaises(RuntimeError):
                p.archive_one(s, 1, download=forbidden)

    def test_restore_exact_zip_without_source_or_overwrite(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("receipt.json", "{}")
        data = buf.getvalue()
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS, {1: (2, len(data), hashlib.sha256(data).hexdigest())}):
            s = LocalStore(Path(d) / "archive")
            p.archive_one(s, 1, download=lambda _: data)
            target = Path(d) / "restored.zip"
            receipt = p.restore_zip(s, 1, target)
            self.assertTrue(receipt["readback_verified"])
            self.assertEqual(target.read_bytes(), data)
            with self.assertRaises(FileExistsError):
                p.restore_zip(s, 1, target)
            s.get = lambda _: b"bad"
            bad = Path(d) / "bad.zip"
            with self.assertRaises(RuntimeError):
                p.restore_zip(s, 1, bad)
            self.assertFalse(bad.exists())

    def test_xema_archive_namespace_and_exact_pin(self):
        run, size, digest = p.ARTIFACTS[17306563302]
        self.assertEqual((run, size, digest), (50480704379, 202170, "8583b442e771b9cc8861f8b8cdb42564fd785538159d605c8ebe8034868c87af"))
        self.assertEqual(p.archive_path(17306563302, run, digest), f"alp/runs/xema-pressure/{run}/17306563302-{digest}.zip")
        self.assertEqual(p.archive_path(17214173306, 50271222528, "d"), "alp/runs/radiation/50271222528/17214173306-d.zip")
        data = b"fixture"
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS, {17306563302: (run, len(data), hashlib.sha256(data).hexdigest())}):
            store = LocalStore(d)
            first = p.archive_one(store, 17306563302, download=lambda _: data)
            self.assertTrue(first["readback_verified"])
            self.assertIn("/xema-pressure/", first["path"])
            second = p.archive_one(store, 17306563302, download=lambda _: self.fail("unexpected download"))
            self.assertEqual(second["status"], "verified_existing")

    def test_xema_restore_uses_same_namespace(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("receipt.json", "{}")
        data = buf.getvalue()
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS, {17306563302: (50480704379, len(data), hashlib.sha256(data).hexdigest())}):
            store = LocalStore(Path(d) / "archive")
            p.archive_one(store, 17306563302, download=lambda _: data)
            target = Path(d) / "restored.zip"
            self.assertTrue(p.restore_zip(store, 17306563302, target)["readback_verified"])
            self.assertEqual(target.read_bytes(), data)


    def test_ifs_index_archive_pin_and_exact_restore(self):
        import io
        import zipfile
        run, size, digest = p.ARTIFACTS[17309379996]
        self.assertEqual((run, size, digest), (50488193443, 5813, "9155a20a81a303030e2ee48a0a070e778edcaa8e3ace2e29302953a4f12e8eb3"))
        self.assertEqual(p.archive_path(17309379996, run, digest),
                         f"alp/runs/ifs-pressure/{run}/17309379996-{digest}.zip")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("receipt.json", "{}")
        data = buf.getvalue()
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS, {
                17309379996: (run, len(data), hashlib.sha256(data).hexdigest())}):
            store = LocalStore(Path(d) / "archive")
            self.assertTrue(p.archive_one(store, 17309379996, download=lambda _: data)["readback_verified"])
            target = Path(d) / "restored.zip"
            self.assertTrue(p.restore_zip(store, 17309379996, target)["readback_verified"])
            self.assertEqual(target.read_bytes(), data)
            self.assertEqual(p.archive_one(store, 17309379996,
                download=lambda _: self.fail("unexpected download"))["status"], "verified_existing")

    def test_station_terrain_archive_pin_and_restore(self):
        import io
        import zipfile
        run, size, digest = p.ARTIFACTS[17311462414]
        self.assertEqual((run, size, digest), (50491955641, 1042, "20c3b155267dfa2753b822d5366a6bc87ea0d534059ff5212e422b23ec89da22"))
        self.assertEqual(p.archive_path(17311462414, run, digest),
                         f"alp/runs/station-terrain/{run}/17311462414-{digest}.zip")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("report.json", "{}")
        data = buf.getvalue()
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS, {
                17311462414: (run, len(data), hashlib.sha256(data).hexdigest())}):
            store = LocalStore(Path(d) / "archive")
            self.assertTrue(p.archive_one(store, 17311462414, download=lambda _: data)["readback_verified"])
            target = Path(d) / "restored.zip"
            self.assertTrue(p.restore_zip(store, 17311462414, target)["readback_verified"])
            self.assertEqual(target.read_bytes(), data)
            self.assertEqual(p.archive_one(store, 17311462414,
                download=lambda _: self.fail("unexpected download"))["status"], "verified_existing")

    def test_station_multiscale_archive_pin_and_restore(self):
        import io
        import zipfile
        run, size, digest = p.ARTIFACTS[17311813920]
        self.assertEqual((run, size, digest), (50493991785, 1554, "e2b8a1ee2697569c35b5e62c0ee2e43d458e937da6fd5a77a38b29ca1f43141b"))
        self.assertEqual(p.archive_path(17311813920, run, digest),
                         f"alp/runs/station-terrain/{run}/17311813920-{digest}.zip")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("report.json", "{}")
        data = buf.getvalue()
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS, {
                17311813920: (run, len(data), hashlib.sha256(data).hexdigest())}):
            store = LocalStore(Path(d) / "archive")
            self.assertTrue(p.archive_one(store, 17311813920, download=lambda _: data)["readback_verified"])
            target = Path(d) / "restored.zip"
            self.assertTrue(p.restore_zip(store, 17311813920, target)["readback_verified"])
            self.assertEqual(target.read_bytes(), data)
            self.assertEqual(p.archive_one(store, 17311813920,
                download=lambda _: self.fail("unexpected download"))["status"], "verified_existing")

    def test_station_exact_grid_archive_pin_and_restore(self):
        import io
        import zipfile
        run, size, digest = p.ARTIFACTS[17313240022]
        self.assertEqual((run, size, digest), (50494942183, 1443, "2cf22abb9a116e8df7ac8344510c6859e2083cc75c87c178c5aa4eedcf8b248e"))
        self.assertEqual(p.archive_path(17313240022, run, digest),
                         f"alp/runs/station-terrain/{run}/17313240022-{digest}.zip")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("report.json", "{}")
        data = buf.getvalue()
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS, {
                17313240022: (run, len(data), hashlib.sha256(data).hexdigest())}):
            store = LocalStore(Path(d) / "archive")
            self.assertTrue(p.archive_one(store, 17313240022, download=lambda _: data)["readback_verified"])
            target = Path(d) / "restored.zip"
            self.assertTrue(p.restore_zip(store, 17313240022, target)["readback_verified"])
            self.assertEqual(target.read_bytes(), data)
            self.assertEqual(p.archive_one(store, 17313240022,
                download=lambda _: self.fail("unexpected download"))["status"], "verified_existing")

    def test_rc4_station_profile_archive_pin_and_restore(self):
        import io
        import zipfile
        run, size, digest = p.ARTIFACTS[17313290708]
        self.assertEqual((run, size, digest), (50495946658, 92127, "622fef0e79c65fb56b1129e7e2c320c8e3400b77a3825440ec9218283dad5032"))
        self.assertEqual(p.archive_path(17313290708, run, digest),
                         f"alp/runs/station-profiles/{run}/17313290708-{digest}.zip")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("forecast/receipt.json", "{}")
        data = buf.getvalue()
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS, {
                17313290708: (run, len(data), hashlib.sha256(data).hexdigest())}):
            store = LocalStore(Path(d) / "archive")
            self.assertTrue(p.archive_one(store, 17313290708, download=lambda _: data)["readback_verified"])
            target = Path(d) / "restored.zip"
            self.assertTrue(p.restore_zip(store, 17313290708, target)["readback_verified"])
            self.assertEqual(target.read_bytes(), data)
            self.assertEqual(p.archive_one(store, 17313290708,
                download=lambda _: self.fail("unexpected download"))["status"], "verified_existing")

    def test_reconciliation_continues_after_failure_and_fails_closed(self):
        import contextlib
        import io
        import json
        with tempfile.TemporaryDirectory() as d:
            store = LocalStore(d)
            with patch.object(p, "archive_one", side_effect=[
                    RuntimeError("private diagnostic"),
                    {"artifact_id": 2, "readback_verified": True}]) as archive:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf), self.assertRaisesRegex(RuntimeError, "1 artifact"):
                    p.archive_all(store, [1, 2])
                self.assertEqual([x.args[1] for x in archive.call_args_list], [1, 2])
                rows = [json.loads(line) for line in buf.getvalue().splitlines()]
                self.assertFalse(rows[0]["readback_verified"])
                self.assertTrue(rows[1]["readback_verified"])
                self.assertNotIn("private diagnostic", buf.getvalue())
