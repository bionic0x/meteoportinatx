import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from pirineo_provider_timing import Journal,provider,summarize

class Timing(unittest.TestCase):
    def test_redact(self):
        self.assertEqual(provider("https://api.open-meteo.com/path?token=SECRET"),"open-meteo")
        self.assertEqual(provider("https://SECRET.example/path"),"other")
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"journal"
            j=Journal(p)
            f=j.wrap(lambda url:42,"http",provider)
            self.assertEqual(f("https://api.open-meteo.com/?key=SECRET"),42)
            self.assertNotIn("SECRET",p.read_text())
            self.assertEqual(summarize(p)["completed"]["http/open-meteo"]["calls"],1)
    def test_unfinished_and_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"journal";j=Journal(p)
            def fail():raise ValueError("private query")
            with self.assertRaises(ValueError):j.wrap(fail,"source",lambda:"fixed")()
            j.emit({"id":99,"kind":"source","name":"pending","event":"start"})
            d=summarize(p)
            self.assertEqual(d["completed"]["source/fixed"]["errors"],1)
            self.assertEqual(d["unfinished"][0]["id"],99)
            self.assertNotIn("private query",json.dumps(d))
