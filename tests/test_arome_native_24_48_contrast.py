import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import arome_native_24_48_contrast as p


class CommonSupport(unittest.TestCase):
    def test_strict_missing_interval_excluded(self):
        ar={name:{"intervals":[{"state":"VERIFIED","kg_m2":1,"cell":[42,2]} for _ in range(48)]} for name in p.POINTS}
        ar["masella"]["intervals"][9]["state"]="UNKNOWN"
        field={"field_sha256":"a"*64,"samples":{name:{"kg_m2":2,"cell":[42,2],"distance_km":1} for name in p.POINTS}}
        result=p.triple(ar,24,{"sf":field},{"SNOW_GSP":field,"SNOW_CON":field})
        self.assertEqual(result["common_points"],3)
        self.assertEqual(result["arome_valid_hours"]["masella"],23)
        self.assertEqual(result["pairs"][0]["arome_kg_m2"],24)
        self.assertEqual(p.triple(ar,48,{"sf":field},{"SNOW_GSP":field})["common_points"],0)
