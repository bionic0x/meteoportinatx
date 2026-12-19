import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_ifs_native_decode import validate, interval

class NativeIFS(unittest.TestCase):
    def row(self, lead, value, **kw):
        m = dict(shortName="strd",paramId=175,centre="ecmf",dataDate=20261218,dataTime=600,
                 typeOfLevel="surface",stepType="accum",stepUnits=1,startStep=0,endStep=lead,units="J m**-2")|kw
        return dict(metadata=m,value=value,native_lat=42.5,native_lon=2.,sha256="test")
    def test_validate(self):
        validate(self.row(9,1)["metadata"],"strd",9)
    def test_three_hour(self):
        r=interval(self.row(9,900000),self.row(12,3600000))
        self.assertEqual(r["mean_w_m2"],250)
        self.assertFalse(r["hourly_mean"])
    def test_cycle(self):
        with self.assertRaises(ValueError):
            interval(self.row(9,0),self.row(12,1,dataTime=1200))
    def test_origin(self):
        with self.assertRaises(ValueError):
            interval(self.row(9,0),self.row(12,1,startStep=9))
    def test_reset(self):
        with self.assertRaises(ValueError):
            interval(self.row(9,1),self.row(12,0))

    def test_workflow_private_archive_gate(self):
        root=Path(__file__).resolve().parents[1]
        text=(root/".github/workflows/alp-ifs-native-decode.yml").read_text()
        contract,decode=text.split("\n  decode:",1)
        self.assertNotIn("secrets.",contract)
        self.assertNotIn("actions/artifacts/",text)
        self.assertIn("github.ref == 'refs/heads/main'",decode)
        self.assertIn("github.repository == 'bionic0x/meteoportinatx'",decode)
        self.assertIn("vars.GDRIVE_ARCHIVE == 'activo'",decode)
        self.assertIn("--restore 17306374615",decode)
