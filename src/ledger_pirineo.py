"""NWP-02 — Ledger prospectivo del Pirineo, en sombra (opcional; nunca cambia lo publicado ni los avisos).

Solo actúa si `METEO_LEDGER` apunta a un directorio PRIVADO fuera del repositorio (mismas garantías que
`ledger_shadow`). Congela ANTES de su ventana:

1. **Puntos 0–72 h** (`pirineo.src_points_om`): temperatura y precipitación horarias de cada modelo (AROME HD,
   ICON-EU, IFS) en los puntos con una estación horaria de Météo-France a ≤3 km y ≤150 m de desnivel
   (MODELOS-PIRINEO-PROTOCOLO §6.1). Una vez por franja de 6 h, a los plazos 6, 12, 24, 36, 48 y 72 h.
   Las observaciones validadas (Q 0/1) de esa estación se registran con el MISMO `site_id` del punto para que el
   ledger pueda emparejarlas; la estación queda en `station_id`.
   Convenciones: temperatura = valor a la hora t, ventana [t, t+1 h); precipitación = acumulado de la hora que
   termina en t, ventana [t−1 h, t), igual que RR1 de Météo-France.
2. **15 días** (`pirineo_meta.run(shadow=...)`): umbral «nieve ≥ 5 cm en el día UTC» con la fracción de miembros
   cruda de cada modelo (incluido AIFS ENS en sombra), de la mezcla operacional y de la mezcla en sombra.
   Una vez por día UTC, plazos D+1 a D+10. Hoy no tienen observación emparejable (NO_COMPARABLE, no 0).

Nada de esto es una probabilidad calibrada ni una habilidad verificada. Cualquier fallo se informa y se ignora.
"""
from __future__ import annotations

import math
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

UTC = timezone.utc
TW_THRESHOLDS = ((-2, "tw_run_le_m2_h"), (-4, "tw_run_le_m4_h"), (-6, "tw_run_le_m6_h"))
NIGHT_START_UTC, NIGHT_HOURS = 17, 16          # 18:00–10:00 hora local de invierno (CET = UTC+1)
POINT_LEADS_H = (6, 12, 24, 36, 48, 72)
META_DAYS = range(1, 11)
SNOW_THRESHOLD_CM = 5.0
MAX_KM, MAX_DZ = 3.0, 150.0
VALIDATED = {"0", "1"}
LICENSE_OM = "CC-BY-4.0"


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _km(a_lat, a_lon, b_lat, b_lon):
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0088 * 2 * math.asin(math.sqrt(h))


def _num(v):
    return float(v) if isinstance(v, (int, float)) and v == v and abs(v) != float("inf") else None


def _tw(t, td, z):
    from weather_core import pressure_hpa_at, wet_bulb_psychro
    return None if t is None or td is None or z is None else wet_bulb_psychro(t, td, pressure_hpa_at(z))


def _dew_from_rh(t, rh):
    if t is None or rh is None or not 0 < rh <= 100:
        return None
    g = math.log(rh / 100) + 17.62 * t / (243.12 + t)
    return 243.12 * g / (17.62 - g)


def longest_run(values, threshold):
    """Racha continua más larga con valor <= umbral. Un hueco (None) corta la racha y anula la noche:
    devuelve None si falta cualquier hora (UNKNOWN no es cero)."""
    if any(v is None for v in values):
        return None
    best = cur = 0
    for v in values:
        cur = cur + 1 if v <= threshold else 0
        best = max(best, cur)
    return best


def nights(hours: list[datetime]):
    """Inicios de noche (17 UTC) cuyas 16 horas están todas en `hours`."""
    have = set(hours)
    for h in sorted(have):
        if h.hour == NIGHT_START_UTC and all(h + timedelta(hours=k) in have for k in range(NIGHT_HOURS)):
            yield h


def pair_sites(pois: list[dict], stations: dict) -> dict:
    """{poi_id: estación MF} con la estación más cercana a ≤3 km y ≤150 m de desnivel."""
    out = {}
    for p in pois:
        z = p.get("alt_dem") or p.get("alt_ref")
        best = None
        for st in stations.values():
            if st.get("lat") is None or st.get("lon") is None or st.get("alt") is None or z is None:
                continue
            d = _km(p["lat"], p["lon"], st["lat"], st["lon"])
            if d <= MAX_KM and abs(st["alt"] - z) <= MAX_DZ and (best is None or d < best[0]):
                best = (d, st)
        if best:
            out[p["id"]] = best[1]
    return out


def slot6(issued: datetime) -> datetime:
    issued = issued.astimezone(UTC)
    return issued.replace(hour=issued.hour - issued.hour % 6, minute=0, second=0, microsecond=0)


def point_records(points: dict, pois: list[dict], stations: dict, issued: datetime) -> tuple[list, list]:
    """(pronósticos, observaciones) para los puntos emparejados. Sin E/S."""
    if not points or points.get("fuente") != "Open-Meteo":
        return [], []
    issued = issued.astimezone(UTC)
    base = slot6(issued)
    pairs = pair_sites(pois, stations)
    pmap = {p["id"]: p for p in pois}
    fcs, obs = [], []
    for pid, st in pairs.items():
        p, serie = pmap[pid], (points.get("puntos") or {}).get(pid) or {}
        times = serie.get("time") or []
        index = {t: i for i, t in enumerate(times)}
        common = {"domain": "pirineo", "site_id": pid, "lat": p["lat"], "lon": p["lon"]}
        for lead in POINT_LEADS_H:
            t = base + timedelta(hours=lead)
            i = index.get(t.strftime("%Y-%m-%dT%H:%M"))
            if i is None or t <= issued:
                continue
            for model, vals in (serie.get("m") or {}).items():
                tw = _tw(_num(((vals or {}).get("temperature_2m") or [None] * len(times))[i]),
                         _num(((vals or {}).get("dew_point_2m") or [None] * len(times))[i]), p.get("alt_dem") or p.get("alt_ref"))
                if tw is not None and t > issued:
                    fcs.append({**common, "event_id": f"pirineo-{t:%Y%m%d}", "valid_from": _iso(t),
                                "valid_to": _iso(t + timedelta(hours=1)), "issued_at": _iso(issued),
                                "provider_run_at": _iso(issued), "provider": "open-meteo", "model": model,
                                "family": "nwp-0-72h", "variable": "wet_bulb_c", "unit": "C", "mode": "amount",
                                "prediction": round(tw, 2), "provenance": "tw-psicro.td-modelo.p-estandar-cota",
                                "source_id": "open-meteo-forecast", "source_license": LICENSE_OM, "baseline": False})
                for var, key, w0, w1 in (("temperature_c", "temperature_2m", t, t + timedelta(hours=1)),
                                         ("precipitation_mm", "precipitation", t - timedelta(hours=1), t)):
                    v = _num(((vals or {}).get(key) or [None] * len(times))[i])
                    if v is None or w0 <= issued:
                        continue
                    fcs.append({**common, "event_id": f"pirineo-{w0:%Y%m%d}", "valid_from": _iso(w0),
                                "valid_to": _iso(w1), "issued_at": _iso(issued), "provider_run_at": _iso(issued),
                                "provider": "open-meteo", "model": model, "family": "nwp-0-72h",
                                "variable": var, "unit": "C" if var == "temperature_c" else "mm", "mode": "amount",
                                "prediction": round(v if var == "temperature_c" else max(0.0, v), 2),
                                "source_id": "open-meteo-forecast", "source_license": LICENSE_OM, "baseline": False})
        # Ventanas de producción de nieve: noches completas dentro de la serie y aún por empezar.
        stamps = [datetime.fromisoformat(x).replace(tzinfo=UTC) for x in times]
        zp = p.get("alt_dem") or p.get("alt_ref")
        for model, vals in (serie.get("m") or {}).items():
            tws = {stamps[k]: _tw(_num(((vals or {}).get("temperature_2m") or [None] * len(times))[k]),
                                  _num(((vals or {}).get("dew_point_2m") or [None] * len(times))[k]), zp)
                   for k in range(len(times))}
            for n0 in nights(stamps):
                if n0 <= issued:
                    continue
                vals_n = [tws[n0 + timedelta(hours=k)] for k in range(NIGHT_HOURS)]
                for thr, var in TW_THRESHOLDS:
                    run = longest_run(vals_n, thr)
                    if run is None:
                        continue
                    fcs.append({**common, "event_id": f"pirineo-{n0:%Y%m%d}", "valid_from": _iso(n0),
                                "valid_to": _iso(n0 + timedelta(hours=NIGHT_HOURS)), "issued_at": _iso(issued),
                                "provider_run_at": _iso(issued), "provider": "open-meteo", "model": model,
                                "family": "nwp-0-72h", "variable": var, "unit": "h", "mode": "amount",
                                "prediction": float(run), "provenance": "tw-psicro.td-modelo.p-estandar-cota.noche-17-09utc",
                                "source_id": "open-meteo-forecast", "source_license": LICENSE_OM, "baseline": False})
        obs_tw = {}
        for r in st.get("serie") or []:
            end = datetime.fromisoformat(r["t"])
            sid = f"mf-{st['id']}"
            o = {**common, "station_id": sid, "qc": "INSTRUMENT_QC_PASS", "source_type": "instrument",
                 "source_id": "meteo-france-base-horaire", "source_license": "Licence-Ouverte-Etalab"}
            if r.get("T") is not None and r.get("QT") in VALIDATED:
                obs.append({**o, "event_id": f"pirineo-{end:%Y%m%d}", "observed_from": _iso(end),
                            "observed_to": _iso(end + timedelta(hours=1)), "variable": "temperature_c",
                            "unit": "C", "value": r["T"]})
            if r.get("QT") in VALIDATED and r.get("QU") in VALIDATED:
                tw = _tw(r.get("T"), _dew_from_rh(r.get("T"), r.get("U")), st.get("alt"))
                if tw is not None:
                    obs_tw[end] = tw
                    obs.append({**o, "event_id": f"pirineo-{end:%Y%m%d}", "observed_from": _iso(end),
                                "observed_to": _iso(end + timedelta(hours=1)), "variable": "wet_bulb_c", "unit": "C",
                                "value": round(tw, 2), "provenance": "tw-psicro.hr-estacion.p-estandar-estacion"})
            if r.get("RR1") is not None and r.get("QRR1") in VALIDATED:
                start = end - timedelta(hours=1)
                obs.append({**o, "event_id": f"pirineo-{start:%Y%m%d}", "observed_from": _iso(start),
                            "observed_to": _iso(end), "variable": "precipitation_mm", "unit": "mm",
                            "value": max(0.0, r["RR1"])})
        for n0 in nights(list(obs_tw)):
            vals_n = [obs_tw[n0 + timedelta(hours=k)] for k in range(NIGHT_HOURS)]
            for thr, var in TW_THRESHOLDS:
                run = longest_run(vals_n, thr)
                if run is not None:
                    obs.append({**o, "event_id": f"pirineo-{n0:%Y%m%d}", "observed_from": _iso(n0),
                                "observed_to": _iso(n0 + timedelta(hours=NIGHT_HOURS)), "variable": var, "unit": "h",
                                "value": float(run), "provenance": "tw-psicro.hr-estacion.p-estandar-estacion.noche-17-09utc"})
    # Una observación debe haber terminado antes de registrarse.
    obs = [o for o in obs if datetime.fromisoformat(o["observed_to"].replace("Z", "+00:00")) <= issued]
    return fcs, obs


def meta_records(extended: dict, shadow: dict, issued: datetime, stations: dict) -> list:
    """Umbral de nieve diaria por modelo, mezcla operacional y mezcla en sombra. Sin E/S."""
    issued = issued.astimezone(UTC)
    today = issued.date()
    out = []

    def add(pid, day, model, family, frac, provider, run=None):
        if frac is None:
            return
        st, level = pid.split(":")
        geo = stations.get(st)
        d0 = datetime.fromisoformat(day).replace(tzinfo=UTC)
        if geo is None or d0 <= issued or (d0.date() - today).days not in META_DAYS:
            return
        out.append({"event_id": f"pirineo-{d0:%Y%m%d}", "domain": "pirineo", "site_id": pid,
                    "lat": geo["lat"], "lon": geo["lon"], "valid_from": _iso(d0), "valid_to": _iso(d0 + timedelta(days=1)),
                    "issued_at": _iso(issued), "provider_run_at": _iso(run or issued), "provider": provider, "model": model,
                    "family": family, "variable": "snowfall_cm", "unit": "cm", "mode": "threshold",
                    "threshold": SNOW_THRESHOLD_CM, "prediction": frac >= 0.5, "probability_raw": round(frac, 3),
                    "source_id": "open-meteo-ensemble", "source_license": LICENSE_OM, "baseline": False})

    fam = shadow.get("familias") or {}
    meta = shadow.get("metadatos_modelos") or {}

    def run_at(model):
        """Ciclo real del modelo si meta.json es coherente; si no, la hora de descarga (declarado)."""
        m = meta.get(model) or {}
        if m.get("ciclo_estado") == "OK" and m.get("ciclo_utc"):
            c = datetime.fromisoformat(m["ciclo_utc"])
            if c <= issued:
                return c
        return issued
    for model, pts in (shadow.get("model_daily") or {}).items():
        for pid, days in pts.items():
            for day, rec in days.items():
                add(pid, day, model, fam.get(model, "unknown"), rec.get("snow_ge5_member_fraction"), "open-meteo",
                    run_at(model))
    for tag, src in (("mezcla-operacional", (extended or {}).get("stations")),
                     (shadow.get("etiqueta", "mezcla-sombra"), shadow.get("stations"))):
        for st, levels in (src or {}).items():
            for level, days in levels.items():
                for day, rec in days.items():
                    add(f"{st}:{level}", day, tag, "mezcla", rec.get("snow_ge5_member_fraction"), "meteoportinatx")
    return out


def _guard(root):
    root = root or os.environ.get("METEO_LEDGER")
    if not root:
        return None, {"estado": "DESACTIVADO"}
    root_path = Path(root).resolve()
    repo = Path(__file__).resolve().parents[1]
    if root_path == repo or repo in root_path.parents:
        return None, {"estado": "RECHAZADO", "motivo": "METEO_LEDGER dentro del repositorio"}
    return root_path, None


def _once(root_path: Path, name: str, key: str) -> bool:
    """True si `key` ya se congeló (marcador por franja); no escribe."""
    try:
        return (root_path / name).read_text().strip() == key
    except OSError:
        return False


def _write(led, fl, kind, items, out, key):
    for item in items:
        try:
            out[key if not led.add(kind, item)["replay"] else "repetidos"] += 1
        except fl.ConflictError:
            out["conflictos"] += 1
        except fl.ValidationError:
            out["rechazados"] += 1


def record_points(points, pois, stations, issued: datetime, root: str | None = None, clock=None) -> dict:
    root_path, off = _guard(root)
    if off:
        return off
    try:
        import forecast_ledger as fl
        led = fl.Ledger(root_path, clock=clock)   # clock solo para pruebas; en el ciclo, reloj real
        fcs, obs = point_records(points, pois, stations, issued)
        key = f"{slot6(issued):%Y-%m-%dT%H}"
        already = _once(root_path, "pirineo_last_point_slot.txt", key)
        out = {"estado": "OK", "pronosticos": 0, "observaciones": 0, "repetidos": 0, "conflictos": 0,
               "rechazados": 0, "puntos_emparejados": len(pair_sites(pois, stations)), "franja_ya_congelada": already}
        _write(led, fl, "forecast", [] if already else fcs, out, "pronosticos")
        _write(led, fl, "observation", obs, out, "observaciones")
        if fcs and not already:
            (root_path / "pirineo_last_point_slot.txt").write_text(key)
        return out
    except Exception as exc:                       # el ciclo meteorológico no depende de esto
        return {"estado": "ERROR", "motivo": type(exc).__name__}


def record_meta(extended, shadow, issued: datetime, stations: dict, root: str | None = None, clock=None) -> dict:
    root_path, off = _guard(root)
    if off:
        return off
    try:
        import forecast_ledger as fl
        led = fl.Ledger(root_path, clock=clock)   # clock solo para pruebas; en el ciclo, reloj real
        key = f"{issued.astimezone(UTC):%Y-%m-%d}"
        if _once(root_path, "pirineo_last_meta_day.txt", key):
            return {"estado": "OK", "dia_ya_congelado": True}
        fcs = meta_records(extended, shadow, issued, stations)
        out = {"estado": "OK", "pronosticos": 0, "repetidos": 0, "conflictos": 0, "rechazados": 0,
               "modelos_sombra": {m: s.get("state") for m, s in (shadow.get("modelos") or {}).items()}}
        _write(led, fl, "forecast", fcs, out, "pronosticos")
        if fcs:
            (root_path / "pirineo_last_meta_day.txt").write_text(key)
            # Horizonte, miembros, variables, ciclo real y hora de descarga de cada modelo (una línea por día).
            import json
            with open(root_path / "pirineo_modelos.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"dia": key, "modelos": shadow.get("metadatos_modelos") or {}},
                                    ensure_ascii=False, sort_keys=True) + "\n")
        return out
    except Exception as exc:
        return {"estado": "ERROR", "motivo": type(exc).__name__}
