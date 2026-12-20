import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import arome_native_model_contrast as c


class NativeContrast(unittest.TestCase):
    def fixture(self):
        return {p:{"intervals":[{"state":"VERIFIED","kg_m2":1,"cell":[42,2]} for _ in range(3)]} for p in c.POINTS}

    def field(self,value):
        return {"field_sha256":"a"*64,"samples":{p:{"kg_m2":value,"cell":[42.1,2.1],"distance_km":10} for p in c.POINTS}}

    def test_exact_windows_and_components(self):
        f={"SNOW_GSP":self.field(.5),"SNOW_CON":self.field(.25)}
        self.assertEqual(c.compare_window(self.fixture(),"ICON-EU",1,f)["pairs"][0]["difference_kg_m2"],.25)
        self.assertEqual(c.compare_window(self.fixture(),"ICON-EU",3,f)["pairs"][0]["difference_kg_m2"],2.25)
        self.assertEqual(c.compare_window(self.fixture(),"ICON-EU",1,{"SNOW_GSP":f["SNOW_GSP"]})["pairs"],[])
        ar=self.fixture()
        ar["masella"]["intervals"][1]["state"]="UNKNOWN"
        self.assertEqual(c.compare_window(ar,"IFS",3,{"sf":self.field(2)})["common_points"],3)

    def test_index_exact_cycle(self):
        row={"param":"sf","levtype":"sfc","date":"20261220","time":"0600","step":"3","stream":"oper","type":"fc","_offset":0,"_length":20}
        self.assertEqual(c.select_ifs(json.dumps(row).encode(),3),row)
        with self.assertRaises(ValueError):
            c.select_ifs(json.dumps(row|{"date":"20261219"}).encode(),3)

    def test_grid_identity_rejects_bad_envelope(self):
        with self.assertRaises(ValueError):
            c.icon_grid_key(b"not GRIB")

    def test_numeric_coordinate_identity(self):
        self.assertEqual(c.coordinate_identity("CLAT"),(0,191,1))
        self.assertEqual(c.coordinate_identity("CLON"),(0,191,2))
        with self.assertRaises(ValueError):
            c.coordinate_identity("ELAT")
