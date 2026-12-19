import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_ifs_fields import select, validate_range


class IFSFieldTests(unittest.TestCase):
    def row(self):
        return {"param":"strd","levtype":"sfc","date":"20261218","time":"0600",
                "stream":"oper","type":"fc","step":"0-9","_offset":100,"_length":20}

    def test_select(self):
        r=self.row()
        index=json.dumps(r).encode()
        self.assertEqual(select(index,9,"strd"),r)
        self.assertIsNone(select(index,12,"strd"))
        self.assertIsNone(select(index,9,"str"))
        with self.assertRaises(ValueError):
            select(index+b"\n"+index,9,"strd")

    def test_range(self):
        data=b"GRIB"+b"\x00\x00\x00\x02"+(20).to_bytes(8,"big")+b"7777"
        validate_range(206,"bytes 100-119/500",data,100,20)
        with self.assertRaises(ValueError):
            validate_range(200,"bytes 100-119/500",data,100,20)
        with self.assertRaises(ValueError):
            validate_range(206,"bytes 101-120/500",data,100,20)
        with self.assertRaises(ValueError):
            validate_range(206,"bytes 100-119/500",data[:-1]+b"0",100,20)
