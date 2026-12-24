"""Status is a deterministic rendering, not fresh operational evidence."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import generate_status  # noqa: E402


class StatusView(unittest.TestCase):
    def setUp(self):
        self.status = json.loads((ROOT / "RELEASE_STATUS.json").read_text(encoding="utf-8"))

    def test_committed_view_is_reproducible(self):
        self.assertEqual(generate_status.render(self.status), (ROOT / "STATUS.md").read_text(encoding="utf-8"))
        self.assertIn(self.status["status_verified_at"], generate_status.render(self.status))
        self.assertIn("No implica frescura", generate_status.render(self.status))

    def test_version_drift_rejected(self):
        bad = copy.deepcopy(self.status)
        bad["working_version"] = "0.0.0"
        with self.assertRaises(ValueError):
            generate_status.render(bad)

    def test_published_acceptance_cannot_be_forged_by_scope_drift(self):
        if self.status.get("release_preparation", {}).get("state") != "PUBLISHED_ACCEPTED":
            return
        for key, value in (("commit", "0"*40), ("source_list_exact", False), ("artifact_sha256", "bad"), ("conclusion", "failure")):
            with self.subTest(key=key):
                bad = copy.deepcopy(self.status)
                bad["publication_verification"]["exact_audit"][key] = value
                with self.assertRaises(ValueError):
                    generate_status.render(bad)
