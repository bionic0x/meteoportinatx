"""ALICE20: descarga documental pública, un intento y sin redirecciones. No usa la red."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alice20_public_sources as a

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/alice20-public-sources.yml"


class Response(io.BytesIO):
    status = 200

    def __init__(self, data):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}


class Sources(unittest.TestCase):
    def run_target(self, result):
        opener = mock.Mock()
        opener.open.side_effect = [result]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(a, "build_opener", return_value=opener) as build, \
                mock.patch.object(sys, "argv", ["x", "--target", "ua06-ii", "--execute", "--out", tmp + "/o"]), \
                mock.patch("sys.stdout", io.StringIO()):
            code = a.main()
            receipt = json.loads((Path(tmp) / "o/receipt.json").read_text())
            files = sorted(p.name for p in (Path(tmp) / "o").iterdir())
        self.assertIsInstance(build.call_args.args[0], a.NoRedirect)
        self.assertEqual(opener.open.call_count, 1)
        return code, receipt, files

    def test_ua06_parts_use_the_official_short_links(self):
        for target, number in (("ua06", 398011), ("ua06-ii", 398012), ("ua06-vii", 398017)):
            self.assertEqual(a.SOURCES[target][0], f"https://intranet.caib.es/sites/serveiassessoramentambiental/f/{number}")
        self.assertEqual(len({s[1] for s in a.SOURCES.values()}), len(a.SOURCES))

    def test_pdf_is_received_without_validation_claims(self):
        code, receipt, files = self.run_target(Response(b"%PDF-1.7 x"))
        self.assertEqual((code, receipt["state"]), (0, "DOCUMENT_OR_CONTAINER_RECEIVED_QC_PENDING"))
        self.assertEqual(files, ["UA06PO-parte-II-planos.pdf", "receipt.json"])
        self.assertFalse(receipt["as_built_verified"])

    def test_redirect_or_html_stays_unknown_and_keeps_no_file(self):
        for result in (HTTPError("https://x", 302, "Found", {}, None), Response(b"<html>login</html>")):
            code, receipt, files = self.run_target(result)
            self.assertEqual((code, receipt["state"], files), (1, "UNKNOWN", ["receipt.json"]))

    def test_new_attempt_is_tied_to_one_predecessor(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("""github.event.before == 'd0eb407a6759135de94dabd9e36d6f098343cb02' && '["ua06","ua06-ii","ua06-vii"]'""", text)
        self.assertIn("github.run_attempt == 1", text)
        self.assertNotIn("secrets.", text)


if __name__ == "__main__":
    unittest.main()
