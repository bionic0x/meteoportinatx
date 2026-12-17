import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import geo05_ax_pistas as p


class PisteOverlay(unittest.TestCase):
    def fixture(self):
        def f(**properties):
            return {"properties":properties}
        geo={"features":[f(capa="pista",osm_id="way/1"),f(capa="pista",osm_id="way/2"),
                         f(capa="canon",osm_id="node/1",pista_estado="asociada_controlada",pista_candidatas=["way/1"]),
                         f(capa="canon",osm_id="node/2",pista_estado="ambigua",pista_candidatas=["way/1","way/2"])]}
        graph={"nodes":[{"id":0,"z_m":1800},{"id":1,"z_m":1700}],
               "edges":[{"way":"way/1","u":0,"v":1,"length_m":100}]}
        weather={"kind":"SHADOW","times":["2026-12-17T00:00:00+00:00"],
                 "assets":[{"id":"node/1","tw_by_model_c":{"m":[-4]}},
                           {"id":"node/2","tw_by_model_c":{"m":[10]}}]}
        return geo,graph,weather

    def test_ambiguity_not_assigned(self):
        r=p.build(*self.fixture())
        a,b=r["pistes"]
        self.assertEqual(a["weather_by_model"]["m"][0]["tw_median_c"],-4)
        self.assertIsNone(b["weather_by_model"]["m"][0]["tw_median_c"])
        self.assertEqual(a["ambiguous_candidates"],["node/2"])
        self.assertIsNone(a["official_open"])

    def test_inventory_mismatch(self):
        geo,graph,weather=self.fixture()
        weather["assets"].pop()
        with self.assertRaises(ValueError):
            p.build(geo,graph,weather)

    def test_missing_is_unknown(self):
        geo,graph,weather=self.fixture()
        weather["assets"][0]["tw_by_model_c"]["m"]=[None]
        r=p.build(geo,graph,weather)["pistes"][0]
        self.assertIsNone(r["weather_by_model"]["m"][0]["tw_median_c"])
        self.assertEqual(r["weather_by_model"]["m"][0]["valid_assets"],0)
