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
        self.assertEqual(len(r.PINS), 27)
        self.assertEqual(sum(v[1] for v in r.PINS.values()), 296961388)
        self.assertEqual(sum(v[4] == "2027-01-02" for v in r.PINS.values()), 8)
        self.assertTrue(r.path_for(r.prospective.ARTIFACT).startswith("regional/prospective/"))

    def test_added_fixed_replay_dependencies(self):
        expected = {
            17314292965: (50499983347, 3085, "5942f1f3d07ab054f4824b65bccd927e1f968716585f0732a3d1984b8ecf6575", "regional-sma-verification-plan"),
            17315576745: (50502947111, 8763, "b13bde0dc00687eb1c0b6fff3d767b587805458d26697aa7b0ee98ae164c182d", "regional-sma-campaign"),
            17315652998: (50503948525, 193698, "6fa01d4b5b1fd268367b333fc64e57318b91a2e8112a497cc399b2e4fdbbff41", "regional-gefs-vertical"),
            17316547720: (50504895851, 285812, "80b1aac8d437f557248d55e3554f22111c8cc621499aa7d6bb4a59821e1e2446", "regional-snowmaking-wind"),
            17316159319: (50505763745, 297103, "91730846ef4cf1c83159be128aee0cda6315fdd5e99ea542ee2ea938f056518e", "regional-directional-sx"),
            17317140939: (50506134272, 8830, "4227d052e567b850ade8a2d4c3279dd1ae7d78a0d7e9de9335355c3e7b9f8d66", "regional-sx-angular"),
            17318224920: (50510957197, 24487, "8cf3309833754674aeca71894a75ff8702a3a06dfb42ed243a3e4659c422ccaf", "regional-masella-native"),
            17319336152: (50511200215, 111298, "b9404bde3a456b1ce45c811ea25c5bcfc20318e9c2db12c6b9c5c241eef7b45c", "regional-masella-per-asset"),
            17319580494: (50511513143, 10244, "cdc3035fb8a6c268b1378888681f70301367c0c4881f7f7f1f750759d3e927a1", "regional-masella-hydraulic"),
            17319346905: (50511768882, 2484, "9f5aea212e841f0d490f75bab68445b625280d8a91502168a65bbc2277468f17", "regional-native-conflict"),
            17319900323: (50512224019, 1767, "64f5da0741d39889e6b60f435092a2ee0debcc4ad733945096f72ce29dc1a904", "regional-masella-artificial-pack"),
            17319452833: (50512439854, 29043, "292b302ec5b6ee06be752b03ccdf3c0c2f1be6966fda902fedc69d98b8e06182", "regional-masella-unique-node"),
            17320050663: (50512710684, 5215, "6dd0fa66de96b48d185fa417f4e500647c7174cd7c9e121dac8312cff21fa1a9", "regional-masella-combined-pack"),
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
