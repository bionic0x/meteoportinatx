"""Regression for SHA256 manifest diagnostics after concurrent merges."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from integrity import manifest_problems


class ManifestDiagnostics(unittest.TestCase):
    def setUp(self):
        self.a = "a" * 64 + "  a.py\n"
        self.b = "b" * 64 + "  b.py\n"
        self.expected = self.a + self.b

    def test_duplicate_with_correct_last_digest(self):
        self.assertIn("duplicate: a.py", manifest_problems(self.a + self.expected, self.expected))

    def test_order_and_trailing_newline(self):
        self.assertEqual(manifest_problems(self.b + self.a, self.expected),
                         ["noncanonical ordering or line endings"])
        self.assertEqual(manifest_problems(self.expected.rstrip(), self.expected),
                         ["noncanonical ordering or line endings"])

    def test_missing_extra_and_malformed(self):
        actual = self.a + "broken\n" + "c" * 64 + "  c.py\n"
        self.assertEqual(manifest_problems(actual, self.expected),
                         ["invalid line 2", "missing: b.py", "unexpected: c.py"])

    def test_changed_hash(self):
        self.assertEqual(manifest_problems("c" * 64 + "  a.py\n" + self.b, self.expected),
                         ["changed: a.py"])

    def test_identical(self):
        self.assertEqual(manifest_problems(self.expected, self.expected), [])
