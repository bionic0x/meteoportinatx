"""METEOREGIONAL v2.0 (docs/meteoregional/01 §3): V2-05, V2-04 y H-03; V2-06 retirado (ver la clase)."""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nowcast_backend as backend  # noqa: E402
import portinatx_degen as d  # noqa: E402


def offline_source(name, kind, _fetch):
    return d.SourceResult(name=name, status="error", kind=kind, detail="prueba sin red")


def gust_channel(level=2, available=True):
    ch = d.Channel("frente_racha", level=level, kind="obs", confidence="media", available=available, local=True)
    ch.data_time = d.now_utc().isoformat()
    ch.evidence.append("LEIB: probable (sintético)")
    return ch


class GustFrontIsLocalHazard(unittest.TestCase):
    """V2-05 / R09: un frente de racha observado sin lluvia queda en el eje de peligro local."""

    def cycle(self, gust):
        with tempfile.TemporaryDirectory() as tmp, patch.object(d, "HOME", Path(tmp)), \
                patch.object(d, "run_source", offline_source), patch.object(d, "ch_gustfront", lambda s: gust):
            return d.cycle({})

    def test_gust_front_without_rain_is_observed_hazard(self):
        snap = self.cycle(gust_channel(level=2))
        hz = snap["observed_local_hazard"]
        self.assertEqual(hz["frente_racha"], {"estado": "OBSERVED", "nivel": "alert", "local": True})
        self.assertEqual(hz["lluvia_pluviometros"]["estado"], "UNKNOWN")   # no hay lluvia medida

    def test_missing_gust_front_is_unknown_not_calm(self):
        snap = self.cycle(gust_channel(level=0, available=False))
        self.assertEqual(snap["observed_local_hazard"]["frente_racha"]["estado"], "UNKNOWN")

    def test_public_view_keeps_gust_front(self):
        self.assertIn("frente_racha", backend.PUBLIC_HAZARD_CHANNELS)
        hz = d.local_hazard_state({"frente_racha": gust_channel(level=3)}, {})
        self.assertEqual(backend._public_hazard(hz)["frente_racha"]["nivel"], "alarm")


class LearningCardMatchesCode(unittest.TestCase):
    """H-03: la ficha publica la misma contracción que aplica el código."""

    def test_shrinkage_constant(self):
        n0 = d.FORENSIC["n0"]
        self.assertEqual(n0, int(n0))
        self.assertIn(f"n_eff/(n_eff+{int(n0)})", d.INDEX_STATUS["aprendizaje"][1])


class DeescalationStaysGaugeGated(unittest.TestCase):
    """V2-06 retirado: sin magnitud de viento medida (PORTUS suspendido) no hay evidencia de viento que
    sustituya al pluviómetro. Regresión del caso que encontró la revisión independiente del 17-12-2026:
    frente de racha ya pasado, radar y pluviómetros sin dato → la bajada desde alert se veta."""

    def test_wind_episode_without_rain_data_holds(self):
        pluvi = d.Channel("pluviometros", level=0, kind="obs", available=False)
        radar = d.Channel("radar", level=0, kind="obs", available=False)
        dec = d.deescalation_decision("alert", "watch", gauges=pluvi, radar=radar, official={"level_now": "quiet"},
                                      manual_hold=None, insufficient=False, dissent=[], anomalies=[], overrides={})
        self.assertEqual(dec["challenger"]["verdict"], "VETO")
        self.assertEqual(dec["decision"], "HOLD")

    def test_no_family_shortcut_in_signature(self):
        import inspect
        params = inspect.signature(d.deescalation_decision).parameters
        self.assertNotIn("elevated_families", params)
        self.assertFalse(hasattr(d, "update_elevated_families"))


class EnsembleDenominator(unittest.TestCase):
    """V2-04 / R06-R07: el motor publica el denominador y el radio; la vista va en el test de navegador."""

    def series(self, members, per_point, metadata=True):
        axis = [(datetime(2026, 12, 17, tzinfo=timezone.utc) + timedelta(hours=i)).isoformat() for i in range(24)]
        payload = {"members": members, "per_point": per_point}
        if metadata:
            payload.update({"member_ids_by_point": [[f"m{i}" for i in range(len(p))] for p in per_point],
                            "time_by_point": [axis for _ in per_point], "expected_points": len(per_point)})
        ens = d.SourceResult("openmeteo_ens", "ok", "ensemble", payload=payload)
        snap = {
            "cycle_id": "NWC-v2-ens", "issued_utc": backend.iso_utc(), "engine": d.VERSION,
            "official_warning": {"level_now": "unknown", "level_36h": "unknown", "verificado": False},
            "warning_changes": [], "observed_local_hazard": d.local_hazard_state({}, {}),
            "operational_precaution": {"level": "quiet", "transition": "="},
            "nowcast": {"level": "quiet", "proposed": "quiet", "transition": "="},
            "level": "quiet", "proposed": "quiet", "transition": "=", "reasons": [], "coverage": 1.0,
            "governance": {"claims": [], "claims_count": {}, "overrides": {}, "predictions": {"summary": {}},
                           "bias_radar_gauge": {}, "episode": {"phase": "QUIET"}},
            "channels": [], "sources": [], "_srcs": {"openmeteo_ens": ens},
        }
        with tempfile.TemporaryDirectory() as tmp, patch.object(d, "HOME", Path(tmp)):
            return d.build_app(snap, {})["series"]["ensemble"]

    def test_zero_of_n_keeps_denominator_and_neighbourhood_radius(self):
        dry = [[0.0] * 24 for _ in range(31)]
        wet_elsewhere = [[1.0] * 24 for _ in range(31)]           # 24 mm en otro punto de la vecindad
        e = self.series(dry, [dry, wet_elsewhere])
        self.assertEqual(e["p24_point"]["10"], 0)
        self.assertEqual(e["p24_point_n"], 31)                    # «0 de 31», no «0 %» sin denominador
        self.assertEqual(e["p24_neigh"]["10"], 1)
        self.assertEqual(e["p24_neigh_n"], 31)
        self.assertGreater(e["p24_neigh_km"], 0)

    def test_single_point_has_explicit_unknown_neighbourhood(self):
        dry = [[0.0] * 24 for _ in range(5)]
        e = self.series(dry, [dry])
        self.assertEqual(e["p24_point_n"], 5)
        self.assertEqual(e["p24_point"]["10"], 0)
        self.assertEqual(e["p24_neigh_n"], 0)
        self.assertIsNone(e["p24_neigh"]["10"])
        self.assertIsNone(e["p24_neigh_km"])
        self.assertEqual(e["total72_n"], 0)

    def test_legacy_payload_is_unknown_even_if_values_are_zero(self):
        dry = [[0.0] * 24 for _ in range(5)]
        e = self.series(dry, [dry], metadata=False)
        self.assertEqual(e["p24_point_n"], 0)
        self.assertIsNone(e["p24_point"]["10"])
        self.assertIsNone(e["p24_neigh"]["10"])

if __name__ == "__main__":
    unittest.main()
