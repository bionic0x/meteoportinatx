"""Shadow replay must read plain and sharded match snapshots identically."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from a1_mf_match_storage import write_matches  # noqa: E402
from a1_shadow_replay import load_snapshot  # noqa: E402

SNAPSHOT = {"kind": "A1_EXPERIMENTAL_MATCH_SNAPSHOT",
            "pairs": [{"pair_id": str(i), "text": "ñ"*50} for i in range(45)]}


class LoadSnapshot(unittest.TestCase):
    def package(self, root, limit):
        names = write_matches(root, SNAPSHOT, limit)
        (root/"indice").mkdir()
        index = {n: hashlib.sha256((root/n).read_bytes()).hexdigest() for n in names}
        (root/"indice"/"1-1.json").write_text(json.dumps({"sha256": index}))
        return names

    def test_plain_without_index(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/"copy.json"
            path.write_text(json.dumps(SNAPSHOT, indent=2))
            self.assertEqual(load_snapshot(path), SNAPSHOT)

    def test_sharded_package(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertGreater(len(self.package(root, 1024)), 1)
            self.assertEqual(load_snapshot(root/"matches.json"), SNAPSHOT)

    def test_sharded_without_index_or_corrupt_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            names = self.package(root, 1024)
            part = root/names[1]
            part.write_bytes(part.read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError, "digest"):
                load_snapshot(root/"matches.json")
            (root/"indice"/"1-1.json").unlink()
            with self.assertRaisesRegex(ValueError, "complete restored package"):
                load_snapshot(root/"matches.json")


if __name__ == "__main__":
    unittest.main()
