import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import geo05_ax_explorador as ae


class AxExplorer(unittest.TestCase):
    def test_safe_embed(self):
        html=ae.render({"name":"</script><script>alert(1)</script>"},"<script>__AX_DATA__</script>")
        self.assertNotIn("<script>alert",html)
        self.assertIn("\\u003c",html)

    def test_inventory_mismatch(self):
        with self.assertRaises(ValueError):
            ae.build({"nodes":[]},{"profiles":{"a":{}}},{"kind":"SHADOW","pistes":[]})

    def test_missing_weather_not_zero(self):
        graph={"nodes":[{"id":0,"lon":1,"lat":42}]}
        profiles={"profiles":{"w":{"points":[{"node":0,"distance_m":0,"z_m":None}],
                                    "length_m":0,"endpoint_drop_m":None}}}
        overlay={"kind":"SHADOW","times":["2026-12-17T00:00:00+00:00"],"pistes":[
            {"osm_id":"w","name":None,"difficulty":None,"controlled_assets":[],"ambiguous_candidates":[],
             "retention_central_72h_pct":None,"retention_valid_assets":0,
             "weather_by_model":{"m":[{"tw_median_c":None,"valid_assets":0}]}}]}
        r=ae.build(graph,profiles,overlay)
        self.assertIsNone(r["pistes"][0]["weather"]["m"][0][0])
        self.assertIsNone(r["pistes"][0]["official_open"])


if __name__=="__main__":
    unittest.main()
