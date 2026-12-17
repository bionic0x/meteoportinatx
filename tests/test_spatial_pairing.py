"""#8 — vecindad con radio real, oleaje modelo/boya emparejado y cotas por vertiente."""
import sys
import unittest
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import portinatx_degen as d  # noqa: E402
import pirineo as pi  # noqa: E402

SR = d.SourceResult


def iso(minutes_ago):
    return (d.now_utc() - timedelta(minutes=minutes_ago)).isoformat()


def hour_str(minutes_ago):
    return (d.now_utc() - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M")


class Neighbourhood(unittest.TestCase):
    def test_radius_is_computed_with_haversine(self):
        expected = max(d.haversine_km(d.SITE["lat"], d.SITE["lon"], d.SITE["lat"] + a, d.SITE["lon"] + b)
                       for a, b in d.CFG["neighborhood"])
        self.assertAlmostEqual(d.neighborhood_km(), expected)
        self.assertGreater(d.neighborhood_km(), 17)            # la antigua etiqueta «±17 km» era falsa

    def test_evidence_shows_the_real_radius(self):
        pr = [1.0] * 24
        src = SR("openmeteo_det", "ok", "model", data_time=iso(5), payload={
            "icon_eu": [{"time": [hour_str(-60 * i) for i in range(24)], "pr": pr, "gust": [], "cape": []}]})
        (ch,) = d.ch_models(src)
        label = f"vecindad ≤{d.neighborhood_km():.0f} km"
        self.assertTrue(any(label in e for e in ch.evidence))
        self.assertFalse(any("±17" in e for e in ch.evidence))


class SeaPairing(unittest.TestCase):
    BUOY = "Boya Dragonera"

    def portus(self, minutes_ago, hm0):
        return SR("portus", "ok", payload={"stations": {self.BUOY: [{"t": iso(minutes_ago), "hm0": hm0, "dmd": 20.0}]}})

    def marine(self, model_minutes_ago, hs, at_buoy=True):
        payload = {"time": [hour_str(0)], "wave_height": [9.9]}        # punto de la bahía: no debe usarse
        if at_buoy:
            payload["_buoys"] = {self.BUOY: {"time": [hour_str(model_minutes_ago)], "wave_height": [hs]}}
        return SR("marine", "ok", "model", payload=payload)

    def check(self, portus, marine):
        ch = d.ch_sea_obs(portus)
        d.sea_model_check(ch, marine, portus)
        return ch

    def test_same_buoy_same_hour_flags_underestimation(self):
        ch = self.check(self.portus(20, 4.0), self.marine(20, 1.7))
        self.assertEqual(ch.metrics["sea_model_pairing"], "PAIRED")
        self.assertTrue(ch.evidence[0].startswith("⚠ el modelo infraestima el oleaje en Boya Dragonera"))
        self.assertEqual(ch.metrics["sea_model_pairs"][0]["mod_hs"], 1.7)

    def test_no_model_at_buoy_is_not_comparable(self):
        ch = self.check(self.portus(20, 4.0), self.marine(20, 1.7, at_buoy=False))
        self.assertEqual(ch.metrics["sea_model_pairing"], "NO_COMPARABLE")
        self.assertFalse(any(e.startswith("⚠ el modelo") for e in ch.evidence))

    def test_model_hour_outside_tolerance_is_not_comparable(self):
        ch = self.check(self.portus(20, 4.0), self.marine(200, 1.7))
        self.assertEqual(ch.metrics["sea_model_pairing"], "NO_COMPARABLE")

    def test_bay_point_maximum_is_never_compared_with_a_buoy(self):
        ch = self.check(self.portus(20, 4.0), self.marine(20, 3.8))   # 9,9 m del punto de la bahía ignorado
        self.assertEqual(ch.metrics["sea_model_pairing"], "PAIRED")
        self.assertFalse(any(e.startswith("⚠ el modelo") for e in ch.evidence))

    def test_latest_valid_observation_selected_by_timestamp(self):
        src = self.portus(20, 4.0)
        src.payload["stations"][self.BUOY].append({"t": iso(80), "hm0": 9.0, "dmd": 20.0})
        ch = self.check(src, self.marine(20, 1.7))
        self.assertEqual(ch.metrics["sea_model_pairs"][0]["obs_hs"], 4.0)

    def test_invalid_heights_never_pair(self):
        for bad in (-1, float("nan"), float("inf"), True):
            with self.subTest(bad=bad):
                ch = self.check(self.portus(20, 4.0), self.marine(20, bad))
                self.assertEqual(ch.metrics["sea_model_pairing"], "NO_COMPARABLE")
                ch = self.check(self.portus(20, bad), self.marine(20, 1.7))
                self.assertEqual(ch.metrics["sea_model_pairing"], "NO_COMPARABLE")

    def test_recalculation_clears_previous_pairs(self):
        src = self.portus(20, 4.0)
        ch = self.check(src, self.marine(20, 1.7))
        d.sea_model_check(ch, None, src)
        self.assertEqual(ch.metrics["sea_model_pairing"], "NO_COMPARABLE")
        self.assertNotIn("sea_model_pairs", ch.metrics)


class SlopeSnowLevels(unittest.TestCase):
    def prof(self, copo_n, copo_s):
        t = d.now_utc().strftime("%Y-%m-%dT%H:%M")
        return {"norte": [{"t": t, "cota_copo_m": copo_n, "tw0_m": copo_n + 300}],
                "sur": [{"t": t, "cota_copo_m": copo_s, "tw0_m": copo_s + 300}]}

    def test_each_point_uses_its_side(self):
        now = d.now_utc()
        prof = self.prof(1200, 1800)
        north = pi.point_snow_levels({"id": "les_angles", "zona": "Capcir", "alt_dem": 1600}, prof, now)
        south = pi.point_snow_levels({"id": "puigcerda", "zona": "Cerdanya", "alt_dem": 1600}, prof, now)
        self.assertEqual((north["perfil"], north["sobre_cota_copo"]), ("norte", True))
        self.assertEqual((south["perfil"], south["sobre_cota_copo"]), ("sur", False))

    def test_censored_level_is_not_below(self):
        """Cota censurada = «≤ superficie»: un punto por debajo de ella no se declara «por debajo de la cota»."""
        t = d.now_utc().strftime("%Y-%m-%dT%H:%M")
        prof = {"norte": [{"t": t, "cota_copo_m": 1100, "cota_estado": "CENSURADA_SUPERFICIE"}]}
        lv = pi.point_snow_levels({"id": "les_angles", "zona": "Capcir", "alt_dem": 900}, prof, d.now_utc())
        self.assertIsNone(lv["sobre_cota_copo"])
        lv = pi.point_snow_levels({"id": "les_angles", "zona": "Capcir", "alt_dem": 1500}, prof, d.now_utc())
        self.assertIs(lv["sobre_cota_copo"], True)

    def test_divide_pass_keeps_worst_freezing_rain_risk(self):
        t = d.now_utc().strftime("%Y-%m-%dT%H:%M")
        prof = {"norte": [{"t": t, "cota_copo_m": None, "riesgo_engelante": True, "riesgo_engelante_estado": "si_segun_modelo"}],
                "sur": [{"t": t, "cota_copo_m": 1500, "riesgo_engelante": False, "riesgo_engelante_estado": "no_segun_modelo"}]}
        lv = pi.point_snow_levels({"id": "envalira", "zona": "Andorra", "alt_dem": 2000}, prof, d.now_utc())
        self.assertEqual(lv["vertiente"], "divisoria")
        self.assertTrue(lv["riesgo_engelante"])
        self.assertEqual(lv["riesgo_engelante_estado"], "si_segun_modelo")

    def test_pas_de_la_casa_is_north_side(self):
        self.assertEqual(pi.vertiente({"id": "pas_casa", "zona": "Andorra"}), "norte")

    def test_divide_pass_takes_the_lower_level(self):
        lv = pi.point_snow_levels({"id": "envalira", "zona": "Andorra", "alt_dem": 2408}, self.prof(1900, 1500),
                                  d.now_utc())
        self.assertEqual((lv["perfil"], lv["cota_copo_m"]), ("sur", 1500))

    def test_western_points_use_their_own_profile_never_the_eastern_one(self):
        t = d.now_utc().strftime("%Y-%m-%dT%H:%M")
        prof = {**self.prof(1200, 1800), "aran": [{"t": t, "cota_copo_m": 1400}], "pallars": [{"t": t, "cota_copo_m": 1700}]}
        aran = pi.point_snow_levels({"id": "baqueira", "zona": "Aran", "alt_dem": 1500}, prof, d.now_utc())
        cerler = pi.point_snow_levels({"id": "cerler", "zona": "Ribagorza", "alt_dem": 1500}, prof, d.now_utc())
        self.assertEqual((aran["vertiente"], aran["perfil"], aran["cota_copo_m"]), ("norte", "aran", 1400))
        self.assertEqual((cerler["vertiente"], cerler["perfil"], cerler["cota_copo_m"]), ("sur", "pallars", 1700))
        # sin el perfil del oeste: UNKNOWN, no el de la Cerdanya o el Ariège
        lv = pi.point_snow_levels({"id": "espot", "zona": "Pallars Sobirà", "alt_dem": 1500}, self.prof(1200, 1800), d.now_utc())
        self.assertEqual((lv["estado"], lv["perfil"]), ("UNKNOWN", None))

    def test_every_profile_zone_has_a_profile_point(self):
        self.assertTrue(set(pi.PERFIL_ZONA.values()) <= set(pi.PROFILE_POINTS))
        for poi in pi.POIS:
            with self.subTest(poi=poi[0]):
                if poi[3] < 1.35:                            # al oeste de Andorra: perfil del oeste obligatorio
                    self.assertIn(poi[5], pi.PERFIL_ZONA)

    def test_missing_profile_is_unknown(self):
        lv = pi.point_snow_levels({"id": "les_angles", "zona": "Capcir", "alt_dem": 1600}, {"sur": []}, d.now_utc())
        self.assertEqual(lv["estado"], "UNKNOWN")
        self.assertIsNone(lv["sobre_cota_copo"])

    def test_every_point_of_interest_has_a_side(self):
        for poi in pi.POIS:
            with self.subTest(poi=poi[0]):
                self.assertIn(pi.vertiente({"id": poi[0], "zona": poi[5]}), ("norte", "sur", "divisoria"))


if __name__ == "__main__":
    unittest.main()
