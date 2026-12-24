"""The versioned receipts must stay byte-exact and readable without network or gh."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo_obs_frozen_receipts as frozen  # noqa: E402
import geo_obs_mask_archive_audit as mask  # noqa: E402
import geo_obs_mask_intersections as intersections  # noqa: E402

SCRIPTS = Path(frozen.__file__).parent
ATMOSPHERE = SCRIPTS.parent / "docs/datos/geo-obs/atmosphere-first-capture-audit-20261219.json"
# These readers need numpy; their pins are matched as text so the check also runs without it.
CUT = SCRIPTS.parent / "docs/datos/geo-obs/alpha-evidence-full-scope-20261224.json"
ALBEDO = (17490173412, 706, "05020bb3d951b8994c4410fef61bea3ad9ce4e7653c26c4de3f11385eb24e54b")
OTHERS = {
    "geo_obs_08_evidence_audit.py": (17323050605, 2431, "7a0315af7081908a45c84c65c3c8741631398ac332b9c17d6323b30ebfdf22a0"),
    "geo_obs_10_alpha_audit.py": (17331307659, 1772, "a6ebbdc785738cc67f83f2ef26cf1ed74c5b38f1f5f20579815245efe9e5eb76"),
    "geo_obs_atmosphere_archive_audit.py": (17323541279, 2501, "8e58372a71a3236719a377e235e92ea54364b5380ed0fb01e0d87b4ffece5f15"),
    "geo_obs_radiation_components.py": (17311445270, 38937, "b0b32cc484506dba0de4fad5fac9416c87be1579cf53b4318c88481f86eb453a"),
}
OFFLINE = mock.patch.object(frozen.subprocess, "run", side_effect=AssertionError("network"))


class FrozenReceipts(unittest.TestCase):
    def test_exact_inventory(self):
        for script, (artifact_id, _, digest) in OTHERS.items():
            text = (SCRIPTS / script).read_text(encoding="utf-8") + ATMOSPHERE.read_text(encoding="utf-8")
            self.assertTrue(str(artifact_id) in text and digest in text and "artifact_zip(" in text, script)
        ref = json.loads(CUT.read_text(encoding="utf-8"))["evidence_refs"]["albedo_native"]
        self.assertEqual((ref["artifact"], ref["zip_sha256"]), (ALBEDO[0], ALBEDO[2]))
        pins = {p[0]: p[1:3] for p in [*mask.PINS, *OTHERS.values(), ALBEDO]}
        self.assertEqual({p.stem for p in frozen.FROZEN.glob("*.zip")}, {str(k) for k in pins})
        with OFFLINE:
            for artifact_id, (size, digest) in pins.items():
                raw = frozen.artifact_zip(artifact_id)
                self.assertEqual((len(raw), hashlib.sha256(raw).hexdigest()), (size, digest))

    def test_mask_audits_run_offline(self):
        with OFFLINE:
            self.assertEqual(len(mask.run()["cases"]), 6)
            self.assertEqual(len(intersections.marginal_audit()["rows"]), 6)

    def test_altered_copy_is_rejected_by_the_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            for pin in mask.PINS:
                raw = frozen.artifact_zip(pin[0])
                (Path(tmp) / f"{pin[0]}.zip").write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
            read = frozen.artifact_zip
            with mock.patch.object(mask, "artifact_zip", side_effect=lambda i: read(i, root=tmp)), \
                 self.assertRaisesRegex(ValueError, "wrong original ZIP"):
                mask.run()

    def test_missing_copy_falls_back_to_github(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(frozen.subprocess, "run", return_value=mock.Mock(stdout=b"zip")) as run:
            self.assertEqual(frozen.artifact_zip(17324009571, root=tmp), b"zip")
            self.assertTrue(run.call_args.args[0][2].endswith("/artifacts/17324009571/zip"))
            self.assertTrue(run.call_args.kwargs["check"])
            with self.assertRaises(ValueError):
                frozen.artifact_zip("../17324009571", root=tmp)

    def test_metadata_uses_the_copy_only_when_github_forgot(self):
        gone = subprocess.CalledProcessError(1, "gh", stderr=b"gh: Not Found (HTTP 404)")
        down = subprocess.CalledProcessError(1, "gh", stderr=b"gh: HTTP 503")
        with mock.patch.object(frozen.subprocess, "run", return_value=mock.Mock(stdout=b'{"id": 1}')):
            self.assertEqual(frozen.artifact_metadata(17323541279), ({"id": 1}, "GITHUB_API"))
        with mock.patch.object(frozen.subprocess, "run", side_effect=gone):
            meta, source = frozen.artifact_metadata(17323541279)
            self.assertEqual((meta["id"], source), (17323541279, "VERSIONED_COPY"))
            self.assertEqual(meta["digest"], "sha256:" + OTHERS["geo_obs_atmosphere_archive_audit.py"][2])
            with self.assertRaises(subprocess.CalledProcessError):
                frozen.artifact_metadata(17323050605)
        expired = subprocess.CalledProcessError(1, "gh", stderr=b"gh: Gone (HTTP 410)")
        with mock.patch.object(frozen.subprocess, "run", side_effect=expired):
            self.assertEqual(frozen.artifact_metadata(17323541279)[1], "VERSIONED_COPY")
        with mock.patch.object(frozen.subprocess, "run", side_effect=down), \
             self.assertRaises(subprocess.CalledProcessError):
            frozen.artifact_metadata(17323541279)

    def test_changed_metadata_is_rejected_from_either_source(self):
        import geo_obs_atmosphere_archive_audit as atmosphere
        pin = json.loads(ATMOSPHERE.read_text(encoding="utf-8"))["control"]
        good = json.loads((frozen.FROZEN / "17323541279.metadata.json").read_text(encoding="utf-8"))
        changes = {"id": 1, "size_in_bytes": 1, "digest": "sha256:0", "created_at": "2026-12-20T00:00:00Z",
                   "workflow_run": {"id": 1}}
        for source in ("GITHUB_API", "VERSIONED_COPY"):
            with mock.patch.object(atmosphere, "artifact_metadata", return_value=(good, source)):
                self.assertEqual(atmosphere.artifact(pin)[2], source)
            for key, value in changes.items():
                with mock.patch.object(atmosphere, "artifact_metadata", return_value=({**good, key: value}, source)), \
                     self.assertRaisesRegex(ValueError, "metadata mismatch"):
                    atmosphere.artifact(pin)

    def test_numpy_audits_reject_changed_bytes(self):
        try:
            import geo_obs_08_evidence_audit as evidence
        except ImportError:
            self.skipTest("numpy")
        pin = evidence.PINS["radiometry"]
        raw = frozen.artifact_zip(pin[0])
        evidence.inspect_zip(raw, pin)
        for changed in (raw + b"x", raw[:-1] + bytes([raw[-1] ^ 1])):
            with self.assertRaisesRegex(ValueError, "frozen ZIP mismatch"):
                evidence.inspect_zip(changed, pin)


if __name__ == "__main__":
    unittest.main()
