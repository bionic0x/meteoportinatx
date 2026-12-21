import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_contemporary_orography import compare,targets


class TerrainRepeat(unittest.TestCase):
    def test_repeat_is_not_independent_altitude(self):
        model={k:{"cell":v,"height_m":1000} for k,v in targets().items()}
        field={"metadata":{"parameterNumber":6},"field_sha256":"a"*64,
               "samples":[{"key":list(k),**v} for k,v in model.items()]}
        r=compare(model,[field])[0]
        self.assertTrue(r["repeatability_1m"])
        self.assertTrue(r["same_parameter_repeat"])
        self.assertFalse(r["explicit_altitude_parameter"])

    def test_incomplete_rejected(self):
        with self.assertRaises(ValueError):
            compare({},[{"samples":[]}])


if __name__=="__main__":
    unittest.main()
