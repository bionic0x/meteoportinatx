"""NWP-02: ledger prospectivo del Pirineo en sombra (sin red)."""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import forecast_ledger as fl  # noqa: E402
import ledger_pirineo as lp  # noqa: E402

UTC = timezone.utc
ISSUED = datetime(2026, 12, 1, 7, 20, tzinfo=UTC)          # franja de 6 h: 06Z
POIS = [{"id": "porte", "lat": 42.5483, "lon": 1.8317, "alt_dem": 1600, "alt_ref": 1600},
        {"id": "lejos", "lat": 42.90, "lon": 1.20, "alt_dem": 900, "alt_ref": 900},
        {"id": "desnivel", "lat": 42.5490, "lon": 1.8320, "alt_dem": 2100, "alt_ref": 2100}]
STATIONS = {"66147001": {"id": "66147001", "lat": 42.552, "lon": 1.833, "alt": 1620, "serie": [
    {"t": "2026-12-01T05:00:00+00:00", "T": -3.1, "QT": "1", "RR1": 0.4, "QRR1": "1", "U": 80, "QU": "1"},
    {"t": "2026-12-01T06:00:00+00:00", "T": -2.0, "QT": "9", "RR1": None, "QRR1": None}]}}


def points():
    t0 = datetime(2026, 12, 1, 0, tzinfo=UTC)
    times = [(t0 + timedelta(hours=k)).strftime("%Y-%m-%dT%H:%M") for k in range(96)]
    # T de −1 a −6,6 °C y Td 2 °C por debajo: Tw cruza −2, −4 y −6 a lo largo de la serie
    m = {mod: {"temperature_2m": [-1.0 - k * 0.06 for k in range(96)],
               "dew_point_2m": [-3.0 - k * 0.06 for k in range(96)], "precipitation": [0.2] * 96}
         for mod in ("meteofrance_arome_france_hd", "icon_eu", "ecmwf_ifs")}
    return {"fuente": "Open-Meteo", "puntos": {p["id"]: {"time": times, "m": m} for p in POIS}}


class Points(unittest.TestCase):
    def test_pairing_rules(self):
        pairs = lp.pair_sites(POIS, STATIONS)
        self.assertEqual(list(pairs), ["porte"])        # 'lejos' > 3 km, 'desnivel' > 150 m

    def test_forecasts_are_future_fixed_leads_and_obs_validated_only(self):
        fcs, obs = lp.point_records(points(), POIS, STATIONS, ISSUED)
        self.assertTrue(fcs)
        self.assertTrue(all(f["site_id"] == "porte" for f in fcs))
        starts = {f["valid_from"] for f in fcs if f["variable"] == "temperature_c"}
        expected = {lp._iso(datetime(2026, 12, 1, 6, tzinfo=UTC) + timedelta(hours=h)) for h in lp.POINT_LEADS_H}
        self.assertEqual(starts, expected)
        self.assertTrue(all(f["valid_from"] > lp._iso(ISSUED) for f in fcs))
        base = [f for f in fcs if f["variable"] in ("temperature_c", "precipitation_mm")]
        self.assertEqual(len(base), 3 * 2 * len(lp.POINT_LEADS_H))
        tw = [f for f in fcs if f["variable"] == "wet_bulb_c"]
        self.assertEqual(len(tw), 3 * len(lp.POINT_LEADS_H))
        self.assertTrue(all(f["provenance"].startswith("tw-psicro") for f in tw))
        # QT=9 (sin validar) no entra; la observación lleva el site_id del punto y la estación en station_id
        self.assertEqual(sorted(o["variable"] for o in obs), ["precipitation_mm", "temperature_c", "wet_bulb_c"])
        self.assertTrue(all(o["site_id"] == "porte" and o["station_id"] == "mf-66147001" for o in obs))

    def test_snowmaking_windows_forecast_full_future_nights_only(self):
        fcs, _ = lp.point_records(points(), POIS, STATIONS, ISSUED)
        win = [f for f in fcs if f["variable"].startswith("tw_run_le")]
        starts = sorted({f["valid_from"] for f in win})
        # serie 01-12 00Z … 04-12 23Z: noches completas que empiezan el 01, 02 y 03 a las 17 UTC
        self.assertEqual(starts, ["2026-12-01T17:00:00Z", "2026-12-02T17:00:00Z", "2026-12-03T17:00:00Z"])
        self.assertEqual(len(win), 3 * 3 * 3)                     # 3 noches × 3 umbrales × 3 modelos
        self.assertTrue(all(0 <= f["prediction"] <= 16 and f["unit"] == "h" for f in win))
        m2 = [f["prediction"] for f in win if f["variable"] == "tw_run_le_m2_h" and f["valid_from"].startswith("2026-12-03")]
        self.assertTrue(all(v == 16 for v in m2))                 # noche fría: toda la noche bajo −2 °C

    def test_longest_run_and_gaps(self):
        self.assertEqual(lp.longest_run([-1, -3, -3, -1, -3], -2), 2)
        self.assertIsNone(lp.longest_run([-3, None, -3], -2))     # hueco: la noche no se puntúa (no es 0)
        self.assertEqual(lp.longest_run([0, 0], -2), 0)

    def test_observed_windows_need_complete_validated_night(self):
        t0 = datetime(2026, 12, 1, 17, tzinfo=UTC)
        serie = [{"t": (t0 + timedelta(hours=k)).isoformat(), "T": -5.0, "QT": "1", "U": 90, "QU": "1"} for k in range(16)]
        st = {"x": {**STATIONS["66147001"], "serie": serie}}
        _, obs = lp.point_records(points(), POIS, st, datetime(2026, 12, 2, 10, tzinfo=UTC))
        runs = {o["variable"]: o["value"] for o in obs if o["variable"].startswith("tw_run")}
        self.assertEqual(runs["tw_run_le_m2_h"], 16.0)
        self.assertEqual(runs["tw_run_le_m6_h"], 0.0)
        serie[3]["QU"] = "9"                                       # una hora sin validar: noche fuera
        _, obs = lp.point_records(points(), POIS, st, datetime(2026, 12, 2, 10, tzinfo=UTC))
        self.assertFalse([o for o in obs if o["variable"].startswith("tw_run")])

    def test_metno_fallback_is_not_frozen(self):
        p = points()
        p["fuente"] = "MET Norway"
        self.assertEqual(lp.point_records(p, POIS, STATIONS, ISSUED), ([], []))

    def test_record_once_per_slot_and_ledger_accepts_records(self):
        with tempfile.TemporaryDirectory() as t:
            first = lp.record_points(points(), POIS, STATIONS, ISSUED, root=t, clock=lambda: ISSUED)
            self.assertEqual(first["estado"], "OK", first)
            self.assertEqual(first["rechazados"], 0)
            self.assertGreater(first["pronosticos"], 0)
            again = lp.record_points(points(), POIS, STATIONS, ISSUED + timedelta(minutes=30), root=t,
                                     clock=lambda: ISSUED + timedelta(minutes=30))
            self.assertTrue(again["franja_ya_congelada"])
            self.assertEqual(again["pronosticos"], 0)
            recs = [r for _, r in fl.Ledger(Path(t), clock=lambda: ISSUED).records("forecast")]
            self.assertTrue(recs)
            self.assertTrue(all(r["status"] == "PROSPECTIVE" for r in recs))

    def test_disabled_and_inside_repo(self):
        self.assertEqual(lp.record_points({}, [], {}, ISSUED, root=None)["estado"], "DESACTIVADO")
        self.assertEqual(lp.record_points({}, [], {}, ISSUED, root=str(ROOT / "x"))["estado"], "RECHAZADO")


class Meta(unittest.TestCase):
    def shadow(self):
        days = {(ISSUED.date() + timedelta(days=k)).isoformat(): {"snow_ge5_member_fraction": 0.4,
                                                                    "snow_ge10_member_fraction": 0.1,
                                                                    "wet_bulb_le0_member_fraction": 0.9}
                for k in range(0, 15)}
        md = {m: {"porte:upper": days} for m in ("ecmwf_ifs025_ensemble", "ecmwf_aifs025_ensemble")}
        st = {"porte": {"upper": {d: {"snow_ge5_member_fraction": 0.4} for d in days}}}
        return {"familias": {"ecmwf_ifs025_ensemble": "ecmwf", "ecmwf_aifs025_ensemble": "ecmwf"},
                "etiqueta": "mezcla-sombra-ampliada",
                "model_daily": md, "stations": st, "modelos": {"ecmwf_aifs025_ensemble": {"state": "OK"}}}, st

    def test_threshold_records_leads_1_to_10_only(self):
        shadow, st = self.shadow()
        recs = lp.meta_records({"stations": st}, shadow, ISSUED, {"porte": {"lat": 42.55, "lon": 1.83}})
        models = {r["model"] for r in recs}
        self.assertEqual(models, {"ecmwf_ifs025_ensemble", "ecmwf_aifs025_ensemble",
                                  "mezcla-operacional", "mezcla-sombra-ampliada"})
        self.assertEqual(len(recs), 4 * 10)            # D+0 y D+11…D+14 fuera
        r = recs[0]
        self.assertEqual((r["mode"], r["threshold"], r["prediction"], r["probability_raw"]), ("threshold", 5.0, False, 0.4))

    def test_real_cycle_used_only_when_coherent(self):
        shadow, st = self.shadow()
        shadow["metadatos_modelos"] = {"ecmwf_aifs025_ensemble": {"ciclo_estado": "OK", "ciclo_utc": "2026-12-01T00:00:00+00:00"},
                                       "ecmwf_ifs025_ensemble": {"ciclo_estado": "INCOHERENTE", "ciclo_utc": "2026-10-06T00:00:00+00:00"}}
        recs = lp.meta_records({"stations": st}, shadow, ISSUED, {"porte": {"lat": 42.55, "lon": 1.83}})
        run = {r["model"]: r["provider_run_at"] for r in recs}
        self.assertEqual(run["ecmwf_aifs025_ensemble"], "2026-12-01T00:00:00Z")
        self.assertEqual(run["ecmwf_ifs025_ensemble"], lp._iso(ISSUED))

    def test_record_meta_once_per_day(self):
        shadow, st = self.shadow()
        with tempfile.TemporaryDirectory() as t:
            out = lp.record_meta({"stations": st}, shadow, ISSUED, {"porte": {"lat": 42.55, "lon": 1.83}}, root=t,
                                 clock=lambda: ISSUED)
            self.assertEqual(out["pronosticos"], 40, out)
            self.assertEqual(out["rechazados"], 0)
            again = lp.record_meta({"stations": st}, shadow, ISSUED + timedelta(hours=3),
                                   {"porte": {"lat": 42.55, "lon": 1.83}}, root=t, clock=lambda: ISSUED)
            self.assertTrue(again["dia_ya_congelado"])


if __name__ == "__main__":
    unittest.main()
