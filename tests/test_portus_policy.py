"""P0 regression: source/cached access forbidden, affected channels UNKNOWN."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import portinatx_degen as d  # noqa: E402
from portus_policy import HOLD, require_public_safe  # noqa: E402


class PortusHold(unittest.TestCase):
    def test_no_network_or_old_cache_and_unknown_channels(self):
        with patch.object(d, "http_get", side_effect=AssertionError("network forbidden")) as http, patch.object(
            d, "_cache_load", side_effect=AssertionError("old cache forbidden")
        ) as cache:
            source = next(fn for name, _, fn in d.SOURCES if name == "portus")()
            self.assertEqual(source.status, "deshabilitado")
            self.assertFalse(source.data_time)
            self.assertIsNone(source.payload)
            with self.assertRaises(PermissionError):
                d._portus_post("/RTData/station/2820?locale=es", [])
            http.assert_not_called()
            cache.assert_not_called()
        for ch in (d.ch_wind_obs(source), d.ch_sea_obs(source)):
            self.assertFalse(ch.available)
        self.assertEqual(d.marine_source_recency(source)["freshness"], "UNKNOWN")

    def test_suspended_portus_pairing_does_not_block_safe_public_core(self):
        src = d.src_portus()
        sea = d.ch_sea_obs(src)
        # Reproduce the actual cycle order, even with an available model.
        model = d.SourceResult("marine", "ok", payload={"_buoys": {}})
        sea.metrics.update(sea_model_pairing="PAIRED", sea_model_pairs=[{"obs_hs": 2}])
        d.sea_model_check(sea, model, src)
        self.assertIsNone(d.sea_pairing_public(sea.metrics))
        self.assertFalse(sea.available)
        self.assertIsNone(sea.data_time)
        require_public_safe("core", {
            "portus_policy": HOLD,
            "sources": [{"name": "portus", "status": src.status, "data_time": src.data_time}],
            "channels": [{"name": sea.name, "available": sea.available, "data_time": sea.data_time}],
            "hazard": {"mar": {"estado": "UNKNOWN"}, "viento": {"estado": "UNKNOWN"}},
        })
        # A true pairing (even a legacy object) must still fail closed.
        with self.assertRaisesRegex(ValueError, "PORTUS P0"):
            require_public_safe("core", {"portus_policy": HOLD, "channels": [
                {"name": sea.name, "pareo_modelo": {"estado": "NO_COMPARABLE", "pares": []}}
            ]})

    def test_historical_wave_ledger_not_used_in_export(self):
        state = {"buoy_ledger": {"Boya Dragonera": {"2026-12-01T00": 401}}}
        with patch.object(d, "forensic_waves", side_effect=AssertionError("restricted derivation")):
            f = d.forensic_bundle(state, {"forense_mar": d.SourceResult("forense_mar", "ok")}, None)
        self.assertEqual(f["oleaje"], {})
        self.assertEqual(f["aprendizaje"]["factor_oleaje"], {})
        self.assertEqual(state["buoy_ledger"]["Boya Dragonera"]["2026-12-01T00"], 401)

    def test_allow_other_marine_products_but_reject_old_or_contaminated_payload(self):
        require_public_safe("mar", {"portus_policy": HOLD, "waves": {"model": {"wave_height": [2]}},
                                    "hf": {"cells": []}})
        require_public_safe("series", {"portus_policy": HOLD, "portus": {}})
        for part, obj in (
            ("core", {"hazard": {"mar": {"estado": "OBSERVED"}}}),
            ("core", {"channels": [{"name": "mar_boyas", "pareo_modelo": {"pares": [{"obs_hs": 2}]}}]}),
            ("mar", {"surge": {"serie": [{"obs": 2}]}}),
            ("mar", {"mareografo": {"serie": [{"nivel": 2}]}}),
            ("forense", {"aprendizaje": {"factor_oleaje": {"model": {"factor": 2}}}}),
        ):
            with self.subTest(part=part, obj=obj):
                with self.assertRaisesRegex(ValueError, "PORTUS P0"):
                    require_public_safe(part, {"portus_policy": HOLD, **obj})
        with self.assertRaisesRegex(ValueError, "PORTUS P0"):
            require_public_safe("mar", {})


if __name__ == "__main__":
    unittest.main()
