import io
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from nivo_source_validation import inspect


class SourceValidation(unittest.TestCase):
    def test_pdf(self):
        self.assertEqual(inspect(b"%PDF-1.4", "pdf")["format"], "PDF")
        with self.assertRaises(ValueError):
            inspect(b"<html>", "pdf")

    def test_json(self):
        self.assertFalse(inspect(b'{"bulletins":[]}', "json")["schema_validated"])

    def test_geometry_not_series(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("a.gml", "<FeatureCollection><featureMember/></FeatureCollection>")
        r = inspect(buf.getvalue(), "zip")
        self.assertEqual(r["gml"][0]["feature_members"], 1)
        self.assertFalse(r["observed_series"])


if __name__ == "__main__":
    unittest.main()
