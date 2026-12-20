"""Offline documentation contracts: no provider or deployment access."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import generate_docs  # noqa: E402
import generate_status  # noqa: E402


class DocumentationTests(unittest.TestCase):
    def setUp(self):
        self.catalogue = json.loads((ROOT / generate_docs.CATALOG).read_text(encoding="utf-8"))

    def test_generated_pages_are_exact(self):
        for name, expected in generate_docs.render_all(self.catalogue).items():
            with self.subTest(name=name):
                self.assertEqual((ROOT / name).read_text(encoding="utf-8"), expected)

    def test_reject_duplicate_and_unrecognized_classification(self):
        duplicate = copy.deepcopy(self.catalogue)
        duplicate["tracks"].append(duplicate["tracks"][0])
        with self.assertRaises(ValueError):
            generate_docs.validate(duplicate)
        invalid = copy.deepcopy(self.catalogue)
        invalid["tracks"][0]["stage"] = "certified"
        with self.assertRaises(ValueError):
            generate_docs.validate(invalid)

    def test_reject_unreviewed_external_reference(self):
        invalid = copy.deepcopy(self.catalogue)
        invalid["tracks"][0]["references"] = ["https://example.org/unknown"]
        with self.assertRaises(ValueError):
            generate_docs.validate(invalid)

    def test_local_links_and_anchors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.md").write_text(
                "[ok](b.md#capítulo) [bad](b.md#missing) [missing](none.md)\n"
                "[external](https://example.org) [outside](../outside.md)\n"
                "~~~\n[example](example.md)\n~~~\n", encoding="utf-8")
            (root / "b.md").write_text("# Capítulo\n", encoding="utf-8")
            errors, local, external = generate_docs.check_links(root, ("a.md",))
            self.assertEqual(local, 4)
            self.assertEqual(external, 1)
            self.assertEqual(len(errors), 3)
            self.assertTrue(any("unresolved anchor" in error for error in errors))
            self.assertTrue(any("outside.md" in error for error in errors))

    def test_duplicate_heading_anchors(self):
        self.assertEqual(generate_docs.anchors("## A\n## A\n"), {"a", "a-1"})

    def test_status_uses_identical_metadata(self):
        status = json.loads((ROOT / "RELEASE_STATUS.json").read_text(encoding="utf-8"))
        es = generate_status.render(status)
        en = generate_status.render_en(status)
        self.assertEqual((ROOT / "STATUS.md").read_text(encoding="utf-8"), es)
        self.assertEqual((ROOT / "STATUS.en.md").read_text(encoding="utf-8"), en)
        for key in ("pages", "render"):
            self.assertIn(status["deployment_verification"][key]["source_commit"], es)
            self.assertIn(status["deployment_verification"][key]["source_commit"], en)
        self.assertIn(status["status_verified_at"], en)
        if status.get("operational_release_ready") is not True:
            self.assertIn("NO GO", es)
            self.assertIn("NO GO", en)


    def test_published_tag_does_not_promote_acceptance(self):
        status = json.loads((ROOT / "RELEASE_STATUS.json").read_text(encoding="utf-8"))
        status["release_preparation"]["state"] = "PUBLISHED_ACCEPTANCE_PENDING"
        status["operational_release_ready"] = False
        status["publication_verification"] = {
            "version": status["release"],
            "tag": "v" + status["release"],
            "commit": "a" * 40,
            "published_at": "2026-12-20T23:26:54Z",
            "state": "PUBLISHED",
            "independent_exact_acceptance": "NOT_ESTABLISHED",
        }
        self.assertIn("Aceptación exacta independiente | No acreditada", generate_status.render(status))
        self.assertIn("Independent exact acceptance | Not established", generate_status.render_en(status))
        invalid = copy.deepcopy(status)
        invalid["publication_verification"]["tag"] = "v0.0.0"
        with self.assertRaises(ValueError):
            generate_status.render(invalid)
        invalid = copy.deepcopy(status)
        invalid["operational_release_ready"] = True
        with self.assertRaises(ValueError):
            generate_status.render(invalid)


if __name__ == "__main__":
    unittest.main()
