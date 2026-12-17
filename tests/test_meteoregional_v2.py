"""METEOREGIONAL v2.0 (docs/meteoregional/01 §3): V2-05, V2-04, H-03 y V2-06."""
import sys
import tempfile
import unittest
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


class WindOnlyDeescalation(unittest.TestCase):
    """V2-06 / R19 por familia: la evidencia de bajada es de la familia que sostuvo el nivel."""

    OFF = {"level_now": "quiet"}

    def decide(self, observed, fams, gauges=None):
        return d.deescalation_decision("alert", "watch", gauges=gauges, radar=None, official=self.OFF,
                                       manual_hold=None, insufficient=False, dissent=[], anomalies=[],
                                       overrides={}, observed=observed, elevated_families=fams)

    def test_wind_episode_proceeds_with_calm_live_wind_and_no_gauge(self):
        dec = self.decide([gust_channel(level=0)], {"viento"})
        self.assertEqual(dec["challenger"]["verdict"], "NO_OBJECTION")
        self.assertEqual(dec["decision"], "PROCEED")

    def test_wind_episode_without_live_wind_holds(self):
        dec = self.decide([gust_channel(level=0, available=False)], {"viento"})
        self.assertEqual(dec["challenger"]["verdict"], "VETO")
        self.assertEqual(dec["decision"], "HOLD")

    def test_wind_episode_holds_if_wind_still_above(self):
        self.assertEqual(self.decide([gust_channel(level=2)], {"viento"})["decision"], "HOLD")

    def test_wind_episode_holds_if_rain_now_observed_above(self):
        rain = d.Channel("radar", level=2, kind="obs", available=True)
        dec = self.decide([gust_channel(level=0), rain], {"viento"})
        self.assertEqual(dec["challenger"]["verdict"], "VETO")
        self.assertIn("radar", dec["challenger"]["reason"])

    def test_rain_and_wind_episode_needs_both(self):
        gauges = d.Channel("pluviometros", level=0, kind="obs", available=True)
        gauges.metrics.update(near_fresh=1, near_rate_max=0.0)
        self.assertEqual(self.decide([gust_channel(level=0)], {"lluvia", "viento"}, gauges)["decision"], "PROCEED")
        self.assertEqual(self.decide([gust_channel(level=0, available=False)], {"lluvia", "viento"},
                                     gauges)["decision"], "HOLD")
        self.assertEqual(self.decide([gust_channel(level=0)], {"lluvia", "viento"})["decision"], "HOLD")

    def test_legacy_call_keeps_gauge_rule(self):
        dec = d.deescalation_decision("alert", "watch", gauges=None, radar=None, official=self.OFF,
                                      manual_hold=None, insufficient=False, dissent=[], anomalies=[], overrides={})
        self.assertEqual(dec["challenger"]["verdict"], "VETO")

    def test_elevated_families_reset_after_episode(self):
        state = {"nowcast_level": "alert"}
        self.assertEqual(d.update_elevated_families(state, [gust_channel(level=2)]), {"viento"})
        self.assertEqual(d.update_elevated_families(state, [gust_channel(level=0)]), {"viento"})  # memoria
        state["nowcast_level"] = "watch"
        self.assertEqual(d.update_elevated_families(state, [gust_channel(level=0)]), set())


class EnsembleDenominator(unittest.TestCase):
    """V2-04 / R06-R07: el motor publica el denominador y el radio; la vista va en el test de navegador."""

    def series(self, members, per_point):
        ens = d.SourceResult("openmeteo_ens", "ok", "model", payload={"members": members, "per_point": per_point})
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

    def test_single_point_has_no_neighbourhood_fields(self):
        dry = [[0.0] * 24 for _ in range(5)]
        e = self.series(dry, [dry])
        self.assertEqual(e["p24_point_n"], 5)
        self.assertNotIn("p24_neigh", e)
        self.assertNotIn("p24_neigh_km", e)

if __name__ == "__main__":
    unittest.main()
