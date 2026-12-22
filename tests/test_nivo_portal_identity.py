import gzip
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from nivo_portal_identity import csv_inventory, select_resource, local_refs, validate_schema

class Identity(unittest.TestCase):
    def test_select(self):
        r = {"title": "donnees_nivologiques_2020", "id": "test"}
        self.assertEqual(select_resource({"resources": [r]}), r)
        with self.assertRaises(ValueError):
            select_resource({"resources": [r, r]})
    def test_csv(self):
        r = csv_inventory(gzip.compress(b"num_massif;dat\n64;20200101\n75;20200101\n"))
        self.assertEqual(r["pyrenees_64_75_rows"], 2)
        self.assertEqual(r["massif75_rows"], 1)
    def test_schema(self):
        with self.assertRaises(ValueError):
            local_refs({"$ref": "https://example.org/a"})
        r = validate_schema({"type": "object", "required": ["bulletins"]}, {})
        self.assertEqual(r["error_count"], 1)
        self.assertFalse(r["schema_validated"])

if __name__ == "__main__":
    unittest.main()
