import hashlib
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import regional_grid_archive_originals as r
from archive_store import LocalStore


class OriginalArchiveTests(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(len(r.PINS), 19)
        self.assertEqual(sum(v[1] for v in r.PINS.values()), 296768020)
        self.assertEqual(sum(v[4] == "2027-01-02" for v in r.PINS.values()), 8)
        self.assertTrue(r.path_for(r.prospective.ARTIFACT).startswith("regional/prospective/"))

    def test_added_fixed_replay_dependencies(self):
        expected = {
            17314292965: (50499983347, 3085, "5942f1f3d07ab054f4824b65bccd927e1f968716585f0732a3d1984b8ecf6575", "regional-sma-verification-plan"),
            17315576745: (50502947111, 8763, "b13bde0dc00687eb1c0b6fff3d767b587805458d26697aa7b0ee98ae164c182d", "regional-sma-campaign"),
            17315652998: (50503948525, 193698, "6fa01d4b5b1fd268367b333fc64e57318b91a2e8112a497cc399b2e4fdbbff41", "regional-gefs-vertical"),
            17316547720: (50504895851, 285812, "80b1aac8d437f557248d55e3554f22111c8cc621499aa7d6bb4a59821e1e2446", "regional-snowmaking-wind"),
            17316159319: (50505763745, 297103, "91730846ef4cf1c83159be128aee0cda6315fdd5e99ea542ee2ea938f056518e", "regional-directional-sx"),
        }
        for aid, pin in expected.items():
            with self.subTest(artifact_id=aid):
                self.assertEqual(r.PINS[aid], (*pin, "2027-03-19"))
                self.assertEqual(r.path_for(aid), f"regional/replay-originals/{pin[0]}/{aid}-{pin[2]}.zip")
        self.assertEqual(len({(v[0], v[3]) for v in r.PINS.values()}), len(r.PINS))
        self.assertEqual(list(r.PINS.values()), sorted(r.PINS.values(), key=lambda v: (v[4], v[1])))

    def test_roundtrip_and_idempotence(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("source.json", "{}")
        raw = b.getvalue()
        with tempfile.TemporaryDirectory() as d, patch.dict(r.PINS, {
                1:(2,len(raw),hashlib.sha256(raw).hexdigest(),"fixture","2027-01-02")}):
            store = LocalStore(Path(d))
            with patch.object(store, "quota", return_value={"libre_bytes": 2*r.RESERVE}):
                self.assertTrue(r.preserve_one(store,1,lambda _:raw)["readback_verified"])
            self.assertEqual(r.preserve_one(store,1,lambda _:self.fail("network"))["status"],
                             "verified_existing")
            target = Path(d)/"restored.zip"
            r.restore(store,1,target)
            self.assertEqual(target.read_bytes(),raw)
            with self.assertRaises(FileExistsError):
                r.restore(store,1,target)

    def test_unknown_quota_before_download(self):
        with tempfile.TemporaryDirectory() as d:
            store = LocalStore(Path(d))
            with patch.object(store,"quota",return_value=None):
                with self.assertRaises(RuntimeError):
                    r.preserve_one(store,next(iter(r.PINS)),lambda _:self.fail("network"))

    def test_reject_unsafe_and_wrong_hash(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:
            z.writestr("../bad","x")
        raw = b.getvalue()
        with patch.dict(r.PINS,{1:(2,len(raw),hashlib.sha256(raw).hexdigest(),"fixture","2027-01-02")}):
            with self.assertRaises(ValueError):
                r.verify(1,raw)
            with self.assertRaises(ValueError):
                r.verify(1,b"bad")
