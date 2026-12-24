import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_xema_multicell import targets, select_station, STATIONS, LEVELS


class FixedSelection(unittest.TestCase):
    def fixture(self):
        rows,geom={},{}
        s=STATIONS["DP"]
        for key,cell in targets().items():
            if key[0]!="DP":continue
            terrain=s["elevation_m"]+(0 if key[1:]==(1,0) else 100)
            geom[key]={"cell":cell,"height_m":terrain}
            for h in range(7):
                rows[key,h]={"cell":cell,"sp":90000,"t2m":280,
                             "levels":{p:{"t":280,"z":(1000+(850-p)*10)*9.80665}
                                       for p in LEVELS if p<900}}
        return rows,geom

    def test_fixed_rank_independent_of_temperature(self):
        rows,geom=self.fixture()
        a=select_station("DP",rows,geom)
        self.assertEqual(a["selected_offset"],[1,0])
        for h in range(7):rows[("DP",1,0),h]["t2m"]=300
        self.assertEqual(select_station("DP",rows,geom)["selected_offset"],[1,0])

    def test_no_geometry_no_selection(self):
        rows,_=self.fixture()
        a=select_station("DP",rows,{})
        self.assertEqual(a["eligible_cells"],0)
        self.assertIsNone(a["selected_offset"])
        self.assertEqual(a["selected_supported"],0)

    def test_below_terrain_rejected(self):
        rows,geom=self.fixture()
        a=select_station("DP",rows,geom)
        nearest=next(c for c in a["candidates"] if c["offset"]==[0,0])
        self.assertEqual(nearest["records"][0]["m2"]["reason"],"BELOW_NATIVE_TERRAIN")
        self.assertIsNotNone(nearest["records"][0]["m1_c"])

    def test_roster(self):
        self.assertEqual(len(targets()),100)


if __name__=="__main__":
    unittest.main()
