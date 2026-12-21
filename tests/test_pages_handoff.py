import io
import json
import sys
import tarfile
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pages_handoff as h


class Handoff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.site = self.root / "site"
        self.bundle = self.root / "site.tar.gz"
        self.dest = self.root / "restored"
        self.now = datetime(2026, 12, 21, 15, tzinfo=timezone.utc)
        self.commit = "a" * 40
        for name in h.REQUIRED:
            path = self.site / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}")
        (self.site / "SHA256SUMS.source.json").write_text(json.dumps({"commit": self.commit}))
        for domain in ("portinatx", "pirineo"):
            obj = dict(issued=self.now.isoformat(), sources=[dict(status="ok")], puntos=[1])
            (self.site / domain / "api/core.json").write_text(json.dumps(obj))
        (self.site / ".nojekyll").write_text("")

    def seal(self):
        return h.seal(self.site, self.bundle, self.commit, "123", self.now)

    def test_roundtrip(self):
        digest = self.seal()
        h.restore(self.dest, self.bundle, self.commit, "123", digest, self.now)
        self.assertEqual(h.inventory(self.site), h.inventory(self.dest))

    def test_stale_at_publish(self):
        digest = self.seal()
        with self.assertRaises(ValueError):
            h.restore(self.dest, self.bundle, self.commit, "123", digest,
                      self.now + timedelta(hours=4, seconds=1))
        self.assertFalse(self.dest.exists())

    def test_wrong_run_or_digest(self):
        digest = self.seal()
        for run, d in (("124", digest), ("123", "b" * 64)):
            with self.assertRaises(ValueError):
                h.restore(self.dest, self.bundle, self.commit, run, d, self.now)
        self.assertFalse(self.dest.exists())

    def test_wrong_commit_rejected(self):
        digest = self.seal()
        with self.assertRaises(ValueError):
            h.restore(self.dest, self.bundle, 'b' * 40, '123', digest, self.now)
        self.assertFalse(self.dest.exists())

    def test_mutated_member_with_new_archive_digest(self):
        self.seal()
        altered = self.root / 'altered.tar.gz'
        with tarfile.open(self.bundle, 'r:gz') as old, tarfile.open(altered, 'w:gz') as new:
            for member in old:
                data = old.extractfile(member).read()
                if member.name == 'index.html':
                    data += b'x'
                    member.size = len(data)
                new.addfile(member, io.BytesIO(data))
        with self.assertRaises(ValueError):
            h.restore(self.dest, altered, self.commit, '123', h.file_sha(altered), self.now)
        self.assertFalse(self.dest.exists())

    def test_private_file_rejected(self):
        (self.site / "config.env").write_text("synthetic")
        with self.assertRaises(ValueError):
            self.seal()

    def test_traversal_rejected(self):
        with tarfile.open(self.bundle, "w:gz") as tar:
            member = tarfile.TarInfo("../outside")
            member.size = 1
            tar.addfile(member, io.BytesIO(b"x"))
        with self.assertRaises(ValueError):
            h.restore(self.dest, self.bundle, self.commit, "123", h.file_sha(self.bundle), self.now)
        self.assertFalse((self.root / "outside").exists())

    def test_symlink_rejected(self):
        (self.site / "link").symlink_to(self.site / "index.html")
        with self.assertRaises(ValueError):
            self.seal()


if __name__ == "__main__":
    unittest.main()
