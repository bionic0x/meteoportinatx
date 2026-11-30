"""OBS-03: control de calidad B0–B3 por estación y variable (implementa docs/OBS-QC-DAVIS.md §2–§4).

Funciones puras sobre series horarias normalizadas (`obs_davis`). Cada prueba deja una marca por hora:
PASA, DUDOSO o FALLA. **Nada se corrige ni se rellena.** La clase se asigna por temporada y por variable, y una
subida a B3 queda `PENDIENTE_REVISION` hasta la revisión independiente: el aprendizaje adaptativo no usa nunca
B0–B2, ni B3 sin revisión (decisión del titular).

Umbrales: propuestas del protocolo, sin calibrar.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from statistics import mean, median, pstdev

UTC = timezone.utc
PASA, DUDOSO, FALLA = "PASA", "DUDOSO", "FALLA"
RANGES = {"t_c": (-40, 40), "hr_pct": (1, 100), "p_estacion_hpa": (500, 1100), "lluvia_1h_mm": (0, 80),
          "racha_ms": (0, 70), "viento_ms": (0, 70), "td_c": (-60, 40)}
META_REQUIRED = ("lat", "lon", "altitud_m", "modelo", "pantalla", "altura_sensor_t_m", "altura_anemometro_m",
                 "pluviometro_calefactado", "zona_horaria_confirmada", "fecha_instalacion")
MAX_AGE = timedelta(minutes=90)          # una observación más vieja no se muestra como actual
MIN_DAYS_SEASON = 60


def _ts(x):
    return x if isinstance(x, datetime) else datetime.fromisoformat(x)


# --- metadatos y representatividad ----------------------------------------------------------------------------
def metadata_gaps(meta: dict | None) -> list[str]:
    meta = meta or {}
    return [k for k in META_REQUIRED if meta.get(k) in (None, "")]


def representativeness(meta: dict, dem_alt_m: float | None, neighbours: list[dict]) -> dict:
    """Representatividad espacial: altitud declarada frente al DEM y vecina de clase A comparable
    (≤25 km, ≤300 m de desnivel, misma posición topográfica). Sin vecina comparable, la variable no pasa de B2."""
    out = {"dif_dem_m": None, "vecina_A": None, "marca": PASA, "motivos": []}
    if dem_alt_m is not None and meta.get("altitud_m") is not None:
        out["dif_dem_m"] = round(meta["altitud_m"] - dem_alt_m, 1)
        if abs(out["dif_dem_m"]) > 100:
            out["marca"] = DUDOSO
            out["motivos"].append("altitud declarada lejos del DEM (>100 m): ¿coordenadas de núcleo?")
    best = None
    for n in neighbours:
        d = _km(meta["lat"], meta["lon"], n["lat"], n["lon"])
        dz = abs(meta["altitud_m"] - n["altitud_m"])
        same = n.get("posicion") == meta.get("posicion") and meta.get("posicion") is not None
        if d <= 25 and dz <= 300 and same and (best is None or d < best[0]):
            best = (d, n["id"], dz)
    if best:
        out["vecina_A"] = {"id": best[1], "km": round(best[0], 1), "desnivel_m": round(best[2])}
    else:
        out["motivos"].append("sin vecina A comparable (≤25 km, ≤300 m, misma posición): máximo B2")
    return out


def _km(a, b, c, d):
    p1, p2 = math.radians(a), math.radians(c)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 6371.0088 * 2 * math.asin(math.sqrt(h))


# --- pruebas por hora -----------------------------------------------------------------------------------------
def check_age(obs: dict, now: datetime) -> str:
    """Antigüedad: más de 90 min → DUDOSO (no se muestra como actual; sigue siendo un dato viejo, no calma)."""
    return DUDOSO if now - _ts(obs["ts_utc"]) > MAX_AGE else PASA


def dedupe(series: list[dict]) -> tuple[list[dict], list[str]]:
    """Duplicados de sello temporal: idénticos → se cuenta uno; distintos con el mismo sello → FALLA ambos."""
    seen, out, notes = {}, [], []
    for o in sorted(series, key=lambda x: _ts(x["ts_utc"])):
        k = _ts(o["ts_utc"])
        if k in seen:
            prev = seen[k]
            same = all(prev.get(v) == o.get(v) for v in RANGES)
            notes.append(f"{k.isoformat()}: duplicado {'idéntico' if same else 'CONTRADICTORIO'}")
            if not same:
                prev["_dup_conflicto"] = True
            continue
        seen[k] = o
        out.append(o)
    return out, notes


def cross_platform_duplicates(stations: list[dict], km=0.3, dz=20) -> list[tuple[str, str]]:
    """Misma estación publicada en varias plataformas (OBS-NET §5): pares a ≤300 m y ≤20 m de desnivel."""
    pairs = []
    for i, a in enumerate(stations):
        for b in stations[i + 1:]:
            if a.get("plataforma") != b.get("plataforma") and _km(a["lat"], a["lon"], b["lat"], b["lon"]) <= km \
                    and abs(a["altitud_m"] - b["altitud_m"]) <= dz:
                pairs.append((a["id"], b["id"]))
    return pairs


def flags_hourly(series: list[dict]) -> list[dict]:
    """Marcas por hora y variable: rango, salto, persistencia, coherencia térmica y duplicado contradictorio."""
    out = []
    for i, o in enumerate(series):
        f = {}
        for v, (lo, hi) in RANGES.items():
            x = o.get(v)
            if x is None:
                continue
            f[v] = PASA if lo <= x <= hi else FALLA
            if v == "hr_pct" and x > 100:
                f[v] = FALLA                                       # se marca, no se recorta
        t, td = o.get("t_c"), o.get("td_c")
        if t is not None and td is not None and td > t + 0.3:      # tolerancia de redondeo
            f["td_c"] = FALLA
            f["coherencia_termica"] = FALLA
        if i:
            p = series[i - 1]
            dt = (_ts(o["ts_utc"]) - _ts(p["ts_utc"])).total_seconds() / 3600
            if t is not None and p.get("t_c") is not None and 0 < dt <= 1 and abs(t - p["t_c"]) > 10:
                f["t_c"] = DUDOSO if f.get("t_c") == PASA else f.get("t_c")
        if o.get("_dup_conflicto"):
            f = {k: FALLA for k in f} or {"duplicado": FALLA}
        out.append({"ts_utc": o["ts_utc"], "marcas": f})
    _persistence(series, out, "t_c", hours=6)
    _persistence(series, out, "hr_pct", hours=24)
    _frozen_wind(series, out)
    return out


def _persistence(series, out, var, hours):
    run_start = 0
    for i in range(1, len(series) + 1):
        cur = series[i].get(var) if i < len(series) else None
        if i < len(series) and cur is not None and cur == series[run_start].get(var):
            continue
        span = (_ts(series[i - 1]["ts_utc"]) - _ts(series[run_start]["ts_utc"])).total_seconds() / 3600
        if series[run_start].get(var) is not None and span >= hours:
            for k in range(run_start, i):
                if out[k]["marcas"].get(var) == PASA:
                    out[k]["marcas"][var] = DUDOSO
        run_start = i


def _frozen_wind(series, out, hours=12):
    run = []
    for i, o in enumerate(series + [{"ts_utc": None}]):
        if o.get("viento_ms") == 0 and o.get("racha_ms") in (0, None) and o["ts_utc"] is not None:
            run.append(i)
            continue
        if run and (_ts(series[run[-1]]["ts_utc"]) - _ts(series[run[0]]["ts_utc"])) >= timedelta(hours=hours):
            for k in run:
                out[k]["marcas"]["viento_ms"] = FALLA
        run = []


# --- coherencia espacial y sesgo de radiación -----------------------------------------------------------------
def spatial_bias(series: list[dict], neighbour: list[dict], var="t_c", night_hours_utc=range(17, 24)) -> dict:
    """Sesgo frente a la vecina A, separando noche y día (UTC). Solo horas con ambos valores."""
    nb = {_ts(o["ts_utc"]): o.get(var) for o in neighbour}
    night, day = [], []
    for o in series:
        k = _ts(o["ts_utc"])
        a, b = o.get(var), nb.get(k)
        if a is None or b is None:
            continue
        (night if k.hour in night_hours_utc or k.hour < 7 else day).append(a - b)
    def stat(x):
        return {"n": len(x), "sesgo": round(mean(x), 2), "de": round(pstdev(x), 2)} if x else {"n": 0, "sesgo": None, "de": None}
    return {"noche": stat(night), "dia": stat(day)}


def radiation_bias(daily_max: list[tuple[float, float, bool, float]]) -> float | None:
    """Mediana de (Tmax estación − Tmax vecina) en días despejados con viento < 2 m/s. Tuplas (est, vec, despejado, viento)."""
    x = [a - b for a, b, clear, wind in daily_max if clear and wind is not None and wind < 2]
    return round(median(x), 2) if x else None


# --- clase por variable ---------------------------------------------------------------------------------------
def classify(variable: str, *, permission_active: bool, meta: dict, flags: list[dict], days_with_data: int,
             bias: dict | None = None, rad_bias: float | None = None, has_neighbour: bool = False,
             operator_default: str | None = None) -> dict:
    """Clase B0–B3 de una variable para una temporada. Devuelve la clase y los motivos (auditable)."""
    why = []
    if not permission_active:
        return {"clase": "B0", "motivos": ["sin permiso vigente"], "revision": None}
    gaps = metadata_gaps(meta)
    if gaps:
        return {"clase": "B0", "motivos": ["faltan metadatos mínimos: " + ", ".join(gaps)], "revision": None}
    marks = [f["marcas"].get(variable) for f in flags if variable in f["marcas"]]
    if not marks:
        return {"clase": "B0", "motivos": ["sin datos de la variable"], "revision": None}
    bad = sum(m != PASA for m in marks) / len(marks)
    fails = sum(m == FALLA for m in marks) / len(marks)
    if fails > 0.25:
        return {"clase": "B0", "motivos": [f"FALLA en {fails:.0%} de las horas"], "revision": None}
    if variable == "nieve":
        return {"clase": "B1" if meta.get("nieve_manual") else "B0", "motivos": ["sensores Davis no miden nieve"], "revision": None}
    ceiling = "B3"
    if variable in ("viento_ms", "racha_ms"):
        h = meta.get("altura_anemometro_m") or 0
        ceiling = "B2" if h >= 10 else "B1"
        why.append(f"anemómetro a {h} m: máximo {ceiling}")
    if variable == "lluvia_1h_mm" and not meta.get("pluviometro_contrastado"):
        ceiling = "B2" if meta.get("pluviometro_calefactado") else "B1"
        why.append("pluviómetro sin contraste oficial")
    if not has_neighbour:
        ceiling = min(ceiling, "B2")
        why.append("sin vecina A comparable")
    if days_with_data < MIN_DAYS_SEASON:
        ceiling = min(ceiling, "B2")
        why.append(f"{days_with_data} días con dato (<{MIN_DAYS_SEASON}): sin evaluación de temporada")
    if variable == "t_c" and rad_bias is not None and rad_bias > 1.0 and meta.get("pantalla") != "aspirada":
        ceiling = min(ceiling, "B2")
        why.append(f"sesgo de radiación {rad_bias:+.1f} °C (T diurna)")
    if variable in ("t_c", "hr_pct") and bias:
        lim_b, lim_sd = (0.5, 1.0) if variable == "t_c" else (5.0, 10.0)
        n = bias.get("noche") or {}
        if n.get("sesgo") is None or abs(n["sesgo"]) > lim_b or (n.get("de") or 0) > lim_sd:
            ceiling = min(ceiling, "B2")
            why.append(f"sesgo nocturno frente a la vecina A fuera de ±{lim_b} (DE ≤ {lim_sd})")
    elif variable in ("t_c", "hr_pct"):
        ceiling = min(ceiling, "B2")
        why.append("sin comparación con vecina A")
    if bad > 0.02:
        ceiling = min(ceiling, "B2")
        why.append(f"{bad:.1%} de horas DUDOSO o FALLA (>2 %)")
    if operator_default:
        ceiling = min(ceiling, operator_default)
        why.append(f"clase inicial del protocolo: {operator_default}")
    return {"clase": ceiling, "motivos": why or ["cumple los criterios"],
            "revision": "PENDIENTE_REVISION" if ceiling == "B3" else None}


def classify_tw(t_class: str, rh_class: str, pressure_declared: bool) -> str:
    """Tw derivada: B3 solo con T y HR en B3 y presión observada o estándar declarada."""
    if "B0" in (t_class, rh_class) or "B1" in (t_class, rh_class):
        return "B0"
    if t_class == rh_class == "B3" and pressure_declared:
        return "B3"
    return "B2"


def usable_for_learning(result: dict) -> bool:
    """El aprendizaje adaptativo solo admitiría B3 con revisión independiente superada (hoy, ninguna)."""
    return result.get("clase") == "B3" and result.get("revision") == "SUPERADA"


def now_utc():
    return datetime.now(UTC)
