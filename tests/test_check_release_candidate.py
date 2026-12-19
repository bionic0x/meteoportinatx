import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_release_candidate import verify


class CandidateTest(unittest.TestCase):
    def test_exact_and_mismatches(self):
        sha = "a"*40
        manifest = b"example source entry\n"
        issued = datetime.now(timezone.utc).isoformat()
        docs = {"SHA256SUMS.source.json": dict(commit=sha, dirty=[], scope="git ls-files",
                                                list="SHA256SUMS.txt", entries=1),
                "portinatx/api/core.json": dict(issued=issued, sources=[dict(status="ok")]),
                "pirineo/api/core.json": dict(issued=issued, puntos=[1], modelos=[1])}
        def pg(rel):
            return manifest if rel == "SHA256SUMS.txt" else json.dumps(docs[rel]).encode()
        def bg(_):
            return dict(status="ok", commit=sha), {}
        self.assertTrue(verify(sha, manifest, pg, bg)["candidate_verified"])
        self.assertFalse(verify(sha, b"wrong\n", pg, bg)["candidate_verified"])
        docs["SHA256SUMS.source.json"]["commit"] = "b"*40
        self.assertFalse(verify(sha, manifest, pg, bg)["candidate_verified"])
        docs["SHA256SUMS.source.json"]["commit"] = sha
        docs["pirineo/api/core.json"]["issued"] = "2000-01-01T00:00:00Z"
        self.assertFalse(verify(sha, manifest, pg, bg)["candidate_verified"])
