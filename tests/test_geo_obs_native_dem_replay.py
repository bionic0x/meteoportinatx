"""Offline native forcing and preview contracts (actual replay in scientific gate)."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_native_dem_replay import self_test as native_test, NODES, node_key  # noqa: E402
from geo_obs_research_preview import build  # noqa: E402
from geo_obs_spatial_operator import canonical,sha  # noqa: E402

class NativeDemTests(unittest.TestCase):
    def test_native(self):
        native_test()

    def test_native_node_identity(self):
        self.assertEqual(len(set(map(node_key,NODES))),3)
        self.assertNotIn((42.5,2.),NODES)

    def test_preview_rejects_tamper(self):
        d={"schema":"geo-obs-native-dem-conditional-replay/0.1","operational":False,
           "ledger_eligible":False,"physical_validation":False,"cycle_utc":"2026-12-18T06:00:00Z",
           "window_start_utc":"2026-12-18T09:00:00Z","initial_swe_kg_m2":120,
           "rows":[],"provenance":{"original_archives":[]},"limitations":["<script>unsafe</script>"]}
        d["sha256_receipt"]=sha(canonical(d))
        raw=canonical(d)
        page=build(raw,sha(raw))
        self.assertIn("NO GO public alpha",page)
        self.assertNotIn("<script>",page)
        with self.assertRaises(ValueError):
            build(raw+b" ",sha(raw))
