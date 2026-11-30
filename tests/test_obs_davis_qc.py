"""OBS-03: conectores Davis (sin red ni credenciales) y QC B0–B3 por variable (datos sintéticos)."""
import io
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import obs_davis as od  # noqa: E402
import obs_qc as qc  # noqa: E402

UTC = timezone.utc
PERM = {"activo": True, "intervalo_min": 30, "atribucion": "Datos: operador X, con permiso", "motivo": "ok"}
WL = {"station_id": 1, "sensors": [
    {"lsid": 1, "data": [{"ts": 1796036400, "temp": 23.0, "hum": 80, "dew_point": 17.6, "wind_speed_last": 4.5,
                          "wind_speed_avg_last_10_min": 4.0, "wind_speed_hi_last_10_min": 11.2, "wind_dir_last": 340,
                          "rainfall_last_60_min_mm": 0.2}]},
    {"lsid": 2, "data": [{"ts": 1796036400, "bar_absolute": 23.62, "bar_sea_level": 30.01}]}]}
GAUGE = {"temp": "-3,4", "tempunit": "C", "dew": "-6.0", "hum": "82", "wspeed": "18", "wgust": "36",
         "windunit": "km/h", "bearing": "315", "press": "1018.2", "pressunit": "hPa", "rainunit": "mm",
         "timeUTC": "2026,12,01,07,30,00"}
META = {"lat": 42.55, "lon": 1.73, "altitud_m": 2080, "modelo": "Vantage Pro2", "pantalla": "pasiva",
        "altura_sensor_t_m": 1.8, "altura_anemometro_m": 2, "pluviometro_calefactado": False,
        "zona_horaria_confirmada": True, "fecha_instalacion": "2019-10-01", "posicion": "collado"}


class Connectors(unittest.TestCase):
    def test_weatherlink_units_and_fields(self):
        o = od.parse_weatherlink_current(WL, "x")
        self.assertEqual(o["t_c"], -5.0)
        self.assertEqual(o["td_c"], -8.0)
        self.assertAlmostEqual(o["racha_ms"], 5.01, places=2)
        self.assertAlmostEqual(o["p_estacion_hpa"], 799.9, places=1)
        self.assertEqual(o["ts_utc"], "2026-11-30T11:00:00+00:00")

    def test_weewx_gauge_comma_decimal_and_units(self):
        o = od.parse_weewx_gauge(GAUGE, "y", None)
        self.assertEqual(o["t_c"], -3.4)
        self.assertEqual(o["racha_ms"], 10.0)
        self.assertIsNone(o["lluvia_1h_mm"])                              # no estándar: ausente, no 0
        self.assertEqual(o["ts_utc"], "2026-12-01T07:30:00+00:00")

    def test_weewx_without_utc_time_is_rejected(self):
        with self.assertRaises(ValueError):
            od.parse_weewx_gauge({**GAUGE, "timeUTC": None}, "y", None)

    def test_no_permission_no_request(self):
        r = od.fetch_station("meteocadi", "s", "weatherlink", permission={"activo": False, "motivo": "sin permiso"},
                             env={}, opener=lambda *a, **k: self.fail("sin red"))
        self.assertEqual(r["estado"], "INACTIVO")

    def test_no_credentials_no_request(self):
        r = od.fetch_station("cnp", "s", "weatherlink", permission=PERM, env={},
                             opener=lambda *a, **k: self.fail("sin red"))
        self.assertEqual(r["estado"], "INACTIVO")

    def test_interval_respected_and_secret_in_header_only(self):
        seen = []

        def opener(req, timeout):
            seen.append(req)
            return io.BytesIO(json.dumps(WL).encode())
        env = {"WEATHERLINK_API_KEY": "k", "WEATHERLINK_API_SECRET": "s3cr3t"}
        last = {}
        r = od.fetch_station("cnp", "123", "weatherlink", permission=PERM, env=env, opener=opener, last_fetch=last, now=1000)
        self.assertEqual(r["estado"], "OK")
        self.assertEqual(r["observacion"]["atribucion"], PERM["atribucion"])
        self.assertNotIn("s3cr3t", seen[0].full_url)
        r2 = od.fetch_station("cnp", "123", "weatherlink", permission=PERM, env=env, opener=opener, last_fetch=last, now=1600)
        self.assertEqual(r2["estado"], "ESPERA")
        self.assertEqual(len(seen), 1)

    def test_failure_is_unknown_without_leaking_url(self):
        def opener(req, timeout):
            raise OSError("https://api.weatherlink.com/v2/current/1?api-key=k")
        r = od.fetch_station("cnp", "1", "weatherlink", permission=PERM,
                             env={"WEATHERLINK_API_KEY": "k", "WEATHERLINK_API_SECRET": "s"}, opener=opener)
        self.assertEqual(r, {"estado": "UNKNOWN", "motivo": "OSError"})


def series(n=72, t=lambda k: -2 + (k % 24) * 0.2, **over):
    t0 = datetime(2026, 12, 1, tzinfo=UTC)
    out = []
    for k in range(n):
        o = {"ts_utc": (t0 + timedelta(hours=k)).isoformat(), "t_c": round(t(k), 1), "td_c": round(t(k) - 2, 1),
             "hr_pct": 80 + k % 5, "viento_ms": 2.0, "racha_ms": 4.0, "p_estacion_hpa": 790.0}
        o.update({kk: v(k) for kk, v in over.items()})
        out.append(o)
    return out


class QC(unittest.TestCase):
    def test_range_and_thermal_coherence_mark_not_correct(self):
        s = series(3)
        s[1]["hr_pct"] = 104
        s[2]["td_c"] = s[2]["t_c"] + 2
        f = qc.flags_hourly(s)
        self.assertEqual(f[1]["marcas"]["hr_pct"], qc.FALLA)
        self.assertEqual(s[1]["hr_pct"], 104)                                # no se recorta
        self.assertEqual(f[2]["marcas"]["coherencia_termica"], qc.FALLA)

    def test_persistence_and_frozen_anemometer(self):
        s = series(30, t=lambda k: 1.0)
        for o in s[:14]:
            o["viento_ms"], o["racha_ms"] = 0, 0
        f = qc.flags_hourly(s)
        self.assertEqual(f[10]["marcas"]["t_c"], qc.DUDOSO)                  # T clavada > 6 h
        self.assertEqual(f[5]["marcas"]["viento_ms"], qc.FALLA)               # viento 0 > 12 h
        self.assertEqual(f[20]["marcas"]["viento_ms"], qc.PASA)

    def test_jump(self):
        s = series(3)
        s[2]["t_c"] = s[1]["t_c"] + 12
        self.assertEqual(qc.flags_hourly(s)[2]["marcas"]["t_c"], qc.DUDOSO)

    def test_duplicates(self):
        s = series(3)
        clean, notes = qc.dedupe(s + [dict(s[1])])
        self.assertEqual(len(clean), 3)
        self.assertIn("idéntico", notes[0])
        bad = dict(s[2], t_c=9.9)
        clean, notes = qc.dedupe(s + [bad])
        self.assertIn("CONTRADICTORIO", notes[0])
        self.assertTrue(all(m == qc.FALLA for m in qc.flags_hourly(clean)[2]["marcas"].values()))

    def test_cross_platform_duplicate(self):
        st = [{"id": "cnp:a", "plataforma": "cnp", "lat": 42.5, "lon": 1.6, "altitud_m": 2000},
              {"id": "mc:a", "plataforma": "meteoclimatic", "lat": 42.5005, "lon": 1.6005, "altitud_m": 2010},
              {"id": "cnp:b", "plataforma": "cnp", "lat": 42.6, "lon": 1.6, "altitud_m": 2000}]
        self.assertEqual(qc.cross_platform_duplicates(st), [("cnp:a", "mc:a")])

    def test_age(self):
        o = {"ts_utc": "2026-12-01T06:00:00+00:00"}
        self.assertEqual(qc.check_age(o, datetime(2026, 12, 1, 8, tzinfo=UTC)), qc.DUDOSO)

    def test_representativeness(self):
        nb = [{"id": "A1", "lat": 42.56, "lon": 1.75, "altitud_m": 2150, "posicion": "collado"},
              {"id": "A2", "lat": 42.56, "lon": 1.75, "altitud_m": 2150, "posicion": "fondo"}]
        r = qc.representativeness(META, 2300, nb)
        self.assertEqual(r["vecina_A"]["id"], "A1")
        self.assertEqual(r["marca"], qc.DUDOSO)                               # 220 m por debajo del DEM

    def test_classes(self):
        flags = qc.flags_hourly(series(72))
        b0 = qc.classify("t_c", permission_active=False, meta=META, flags=flags, days_with_data=90)
        self.assertEqual(b0["clase"], "B0")
        b0m = qc.classify("t_c", permission_active=True, meta={**META, "pantalla": None}, flags=flags, days_with_data=90)
        self.assertEqual(b0m["clase"], "B0")
        good = {"noche": {"n": 40, "sesgo": 0.2, "de": 0.6}}
        b3 = qc.classify("t_c", permission_active=True, meta=META, flags=flags, days_with_data=90, bias=good,
                         rad_bias=0.4, has_neighbour=True)
        self.assertEqual((b3["clase"], b3["revision"]), ("B3", "PENDIENTE_REVISION"))
        self.assertFalse(qc.usable_for_learning(b3))                         # sin revisión, no aprende
        short = qc.classify("t_c", permission_active=True, meta=META, flags=flags, days_with_data=20, bias=good,
                            rad_bias=0.4, has_neighbour=True)
        self.assertEqual(short["clase"], "B2")
        rad = qc.classify("t_c", permission_active=True, meta=META, flags=flags, days_with_data=90, bias=good,
                          rad_bias=1.6, has_neighbour=True)
        self.assertEqual(rad["clase"], "B2")
        wind = qc.classify("viento_ms", permission_active=True, meta=META, flags=flags, days_with_data=90, has_neighbour=True)
        self.assertEqual(wind["clase"], "B1")                                # anemómetro a 2 m
        rain = qc.classify("lluvia_1h_mm", permission_active=True, meta=META,
                           flags=qc.flags_hourly(series(72, lluvia_1h_mm=lambda k: 0.0)), days_with_data=90, has_neighbour=True)
        self.assertEqual(rain["clase"], "B1")
        cynp = qc.classify("t_c", permission_active=True, meta=META, flags=flags, days_with_data=90, bias=good,
                           rad_bias=0.4, has_neighbour=True, operator_default="B2")
        self.assertEqual(cynp["clase"], "B2")
        self.assertEqual(qc.classify_tw("B3", "B3", True), "B3")
        self.assertEqual(qc.classify_tw("B3", "B1", True), "B0")
        self.assertEqual(qc.classify_tw("B2", "B3", True), "B2")

    def test_spatial_and_radiation_bias(self):
        a = series(48)
        b = series(48, t=lambda k: -2.5 + (k % 24) * 0.2)
        r = qc.spatial_bias(a, b)
        self.assertAlmostEqual(r["noche"]["sesgo"], 0.5, places=1)
        self.assertEqual(qc.radiation_bias([(10, 8, True, 1.0), (9, 8, True, 1.5), (12, 8, False, 1.0)]), 1.5)


if __name__ == "__main__":
    unittest.main()
