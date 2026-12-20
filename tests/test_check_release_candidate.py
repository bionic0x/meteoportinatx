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
                "portinatx/api/core.json": dict(issued=issued, sources=[dict(name="radar", status="ok")],
                                                   channels=[dict(name="radar", kind="obs", available=True, data_time=issued)]),
                "pirineo/api/core.json": dict(issued=issued, puntos=[{"id": "test", "modelos": {"icon_eu": {
            "tmin24": -3., "tmax24": 2., "pr24": 0.,
            "coverage": {"temperature_2m:0-24h": {"valid": 24, "expected": 24, "complete": True},
                         "precipitation:0-24h": {"valid": 24, "expected": 24, "complete": True}}}}}], modelos=["icon_eu"])}
        def pg(rel):
            return manifest if rel == "SHA256SUMS.txt" else json.dumps(docs[rel]).encode()
        def bg(_):
            return dict(status="ok", commit=sha), {}
        self.assertTrue(verify(sha, manifest, pg, bg)["candidate_verified"])
        self.assertFalse(verify(sha, b"wrong\n", pg, bg)["candidate_verified"])
        docs["SHA256SUMS.source.json"]["commit"] = "b"*40
        self.assertFalse(verify(sha, manifest, pg, bg)["candidate_verified"])
        docs["SHA256SUMS.source.json"]["commit"] = sha
        coast = docs["portinatx/api/core.json"]
        channels = coast["channels"]
        coast["channels"] = []
        result = verify(sha, manifest, pg, bg)
        self.assertFalse(result["candidate_verified"])
        self.assertEqual(result["coastal_coverage"]["state"], "UNKNOWN")
        coast["channels"] = channels
        core = docs["pirineo/api/core.json"]
        points = core["puntos"]
        core["puntos"] = [{"id": "test", "modelos": {"icon_eu": {}}}]
        result = verify(sha, manifest, pg, bg)
        self.assertFalse(result["candidate_verified"])
        self.assertEqual(result["mountain_point_coverage"]["state"], "UNKNOWN")
        core["puntos"] = points
        docs["pirineo/api/core.json"]["issued"] = "2000-01-01T00:00:00Z"
        self.assertFalse(verify(sha, manifest, pg, bg)["candidate_verified"])
