import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import regional_solar_private_restore as r
from regional_grid_archive_originals import PINS


class SolarRestoreTests(unittest.TestCase):
    def fixture(self, root, bad_digest=False):
        files = {}
        nodes = {}
        for key, name in r.NODES.items():
            lat, lon = map(float, key.split(","))
            files[name] = json.dumps({"latitude": lat, "longitude": lon, "elevation": 1800.}).encode()
            nodes[key] = {"file": name, "sha256": r.sha(files[name]),
                          "location": [lat, lon, 1800.], "state": "PARTIAL_OR_UNKNOWN"}
        if bad_digest:
            nodes["42.5,1.5"]["sha256"] = "0" * 64
        tiles = {}
        for i in range(8):
            name = f"dem/10/517/{i}.png"
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(bytes([i]))
            tiles[name] = r.sha(path.read_bytes())
        files["manifest.json"] = json.dumps({
            "experimental": True, "period": ["2026-12-20T00:00:00+00:00", "2026-12-23T00:00:00+00:00"],
            "nodes": nodes, "terrain_tile_sha256": tiles}).encode()
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for name, data in files.items():
                z.writestr(name, data)
        return b.getvalue(), files

    def test_exact_restore_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            raw, files = self.fixture(root)
            pin = (1, len(raw), r.sha(raw), "fixture", "2027-01-02")
            with patch.dict(PINS, {r.ARTIFACT: pin}), patch.object(r, "checked_existing", return_value=raw):
                target = root / "solar"
                result = r.materialize(None, root, target)
                self.assertEqual(result["terrain_tiles_verified"], 8)
                self.assertEqual(result["weather_nodes_verified"], 2)
                self.assertFalse(result["scientific_replay_executed"])
                self.assertEqual(set(result["native_states"].values()), {"PARTIAL_OR_UNKNOWN"})
                for name, data in files.items():
                    self.assertEqual((target / name).read_bytes(), data)
                with self.assertRaises(FileExistsError):
                    r.materialize(None, root, target)

    def test_reject_inner_digest_and_terrain_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for bad_digest in (True, False):
                raw, _ = self.fixture(root, bad_digest)
                if not bad_digest:
                    (root / "dem/10/517/0.png").write_bytes(b"corrupt")
                pin = (1, len(raw), r.sha(raw), "fixture", "2027-01-02")
                with patch.dict(PINS, {r.ARTIFACT: pin}), patch.object(r, "checked_existing", return_value=raw):
                    target = root / "solar"
                    with self.assertRaises(ValueError):
                        r.materialize(None, root, target)
                    self.assertFalse(target.exists())

    def test_missing_original_fails_closed(self):
        with tempfile.TemporaryDirectory() as d, patch.object(r, "checked_existing", return_value=None):
            target = Path(d) / "solar"
            with self.assertRaises(FileNotFoundError):
                r.materialize(None, Path(d), target)
            self.assertFalse(target.exists())

    def test_cli_uses_actual_repository_terrain_root(self):
        root = r.terrain_root()
        self.assertEqual(root, Path(__file__).resolve().parents[1] / "lab/terrain/data")
        self.assertTrue((root / "dem/10/517/378.png").is_file())
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "solar"
            with patch.dict(r.os.environ, {"GITHUB_REPOSITORY":"bionic0x/meteoportinatx",
                            "GITHUB_REF":"refs/heads/main", "GITHUB_EVENT_NAME":"push"}), \
                 patch.object(sys, "argv", ["restore", "--out", str(target)]), \
                 patch.object(r, "GDriveStore") as store, \
                 patch.object(r, "materialize", return_value={}) as materialize:
                r.main()
                materialize.assert_called_once_with(store.return_value, root, target)
