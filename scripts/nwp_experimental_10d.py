#!/usr/bin/env python3
"""Previsión EXPERIMENTAL a 10 días: ventanas de producción de nieve por estación de esquí y cota, por familia.

    python scripts/nwp_experimental_10d.py --out docs/datos/nwp-experimental

Qué calcula, para cada estación, cota y noche (17–09 UTC = 18–10 h CET), de D+0 a D+9:
- por modelo: fracción de miembros con una racha continua de **≥ N h** (N = 4) con Tw ≤ −2, −4 y −6 °C;
- por familia (ECMWF = IFS ENS + AIFS ENS; NCEP = GEFS; CMC = GEPS; UKMO = MOGREPS-G): media de sus modelos;
- conjunto: media **uniforme** de las familias presentes esa noche, con el número de familias declarado.

Tw: ecuación psicrométrica (`weather_core.wet_bulb_psychro`) con T y Td del miembro y la presión estándar de la
cota.

**Perfil vertical (por defecto).** Como F3: se pide la columna del modelo en su superficie real (elevation=nan) con
850 y 700 hPa, y T y Td se interpolan en altura dentro del perfil de cada miembro (`f3_prevision10d.perfil_en_cota`).
Con gradiente fijo, la T a 2 m de la superficie del modelo se extrapola hacia arriba: si esa superficie está en un
fondo frío (Masella: celda a 1.250 m), el frío de la cubeta se proyecta a las pistas. Emisión del 15-12-2026
(`docs/datos/previsiones/20261215T0106Z/ventanas-innivacion.json`), Masella a 1.900 m, noches del 15 y el 16:
0,05 y 0,39 con perfil frente a 0,99 con gradiente fijo. Open-Meteo no sirve 800 ni 750 hPa (sondeo en
`docs/datos/sondeos/sondeo-20261215.json`): entre 850 y 700 hPa solo cabe interpolar. Una cota bajo la
superficie del modelo o por encima de 700 hPa no tiene perfil: el miembro queda fuera esa noche (UNKNOWN, no 0).
Solo IFS ENS, AIFS ENS y GEFS sirven niveles de presión completos en Open-Meteo; GEM y MOGREPS no (SIN_PERFIL), y
ICON-EU-EPS y AIGEFS no sirven Td (SIN_TW). Ninguno se cuenta como «sin ventana».

**Referencia con gradiente fijo** (`--referencia-gradiente-fijo`): el cálculo anterior (Open-Meteo baja la T a la cota
con un gradiente fijo, sin inversiones), para comparar. No entra en el conjunto.
Es una fracción cruda de miembros, sin calibrar; no es una probabilidad ni un aviso. Experimental y en sombra: no
entra en el motor ni en la web.
"""
import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from weather_core import pressure_hpa_at, wet_bulb_psychro  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from f3_prevision10d import perfil_en_cota, td  # noqa: E402

UTC = timezone.utc
N_HOURS = 4
THRESHOLDS = (-2, -4, -6)
NIGHTS = 10
COTAS = (1600, 1900, 2200, 2500)
# Estaciones de esquí (coordenadas aproximadas del dominio; base y cima de referencia, no del DEM).
SITES = {
    "masella": ("Masella", 42.35, 1.90, 1600, 2535),
    "la_molina": ("La Molina", 42.336, 1.940, 1700, 2537),
    "font_romeu": ("Font-Romeu / Pyrénées 2000", 42.505, 2.039, 1750, 2213),
    "les_angles": ("Les Angles", 42.577, 2.075, 1600, 2376),
    "formigueres": ("Formiguères", 42.615, 2.104, 1700, 2350),
    "porte": ("Porté-Puymorens", 42.548, 1.832, 1600, 2471),
    "pas_grau_roig": ("Pas de la Casa / Grau Roig", 42.542, 1.733, 2050, 2600),
    "soldeu": ("Soldeu / El Tarter", 42.577, 1.667, 1710, 2560),
    "arcalis": ("Ordino-Arcalís", 42.633, 1.483, 1940, 2625),
}
MODELS = {  # modelo: (familia, aporta Tw, sirve perfil 850/700 hPa completo en Open-Meteo, comprobado el 15-12-2026)
    "ecmwf_ifs025_ensemble": ("ecmwf", True, True), "ecmwf_aifs025_ensemble": ("ecmwf", True, True),
    "ncep_gefs_seamless": ("ncep", True, True), "ncep_aigefs025": ("ncep", False, False),
    "dwd_icon_eu_eps": ("dwd", False, False), "gem_global_ensemble": ("cmc", True, False),
    "ukmo_global_ensemble_20km": ("ukmo", True, False),
}
FIELDS = ("temperature_2m", "dew_point_2m", "snowfall")
FIELDS_PERFIL = ("temperature_2m", "relative_humidity_2m", "temperature_850hPa", "relative_humidity_850hPa",
                 "geopotential_height_850hPa", "temperature_700hPa", "relative_humidity_700hPa",
                 "geopotential_height_700hPa")
URL = "https://ensemble-api.open-meteo.com/v1/ensemble"


def points():
    return [{"id": f"{k}:{z}", "site": k, "z": z, "lat": v[1], "lon": v[2], "en_rango": v[3] - 100 <= z <= v[4] + 100}
            for k, v in SITES.items() for z in COTAS]


def fetch(model, pts, days=NIGHTS + 1):
    q = {"latitude": ",".join(str(p["lat"]) for p in pts), "longitude": ",".join(str(p["lon"]) for p in pts),
         "elevation": ",".join(str(p["z"]) for p in pts), "models": model, "hourly": ",".join(FIELDS),
         "forecast_days": days, "timezone": "UTC"}
    with urllib.request.urlopen(URL + "?" + urllib.parse.urlencode(q), timeout=180) as r:
        data = json.loads(r.read())
    return data if isinstance(data, list) else [data]


def fetch_perfil(model, days=NIGHTS + 1):
    """Una columna por estación en la superficie real del modelo (elevation=nan), con 850 y 700 hPa."""
    q = {"latitude": ",".join(str(v[1]) for v in SITES.values()), "longitude": ",".join(str(v[2]) for v in SITES.values()),
         "elevation": ",".join("nan" for _ in SITES), "models": model, "hourly": ",".join(FIELDS_PERFIL),
         "forecast_days": days, "timezone": "UTC"}
    with urllib.request.urlopen(URL + "?" + urllib.parse.urlencode(q), timeout=180) as r:
        data = json.loads(r.read())
    return dict(zip(SITES, data if isinstance(data, list) else [data]))


def model_windows_perfil(row, z, today):
    """Como `model_windows`, con Tw interpolada en el perfil del miembro. Miembro sin perfil en la cota: fuera."""
    h = row.get("hourly") or {}
    zs = row.get("elevation")
    mids = list(members(h, "temperature_2m"))
    cache = {var: members(h, var) for var in FIELDS_PERFIL}

    def tw(mid, i):
        def v(var):
            ser = cache[var].get(mid)
            return ser[i] if ser is not None and i < len(ser) else None
        t2, rh2 = v("temperature_2m"), v("relative_humidity_2m")
        if zs is None or t2 is None:
            return None
        niv = [(v("geopotential_height_850hPa"), v("temperature_850hPa"), v("relative_humidity_850hPa")),
               (v("geopotential_height_700hPa"), v("temperature_700hPa"), v("relative_humidity_700hPa"))]
        t, d = perfil_en_cota(zs, t2, td(t2, rh2), niv, z)
        return None if t is None or d is None else wet_bulb_psychro(t, d, pressure_hpa_at(z))
    res = {}
    for n0, idxs in night_starts(h.get("time") or [], today):
        hits = {thr: 0 for thr in THRESHOLDS}
        n = 0
        for mid in mids:
            vals = [tw(mid, i) for i in idxs]
            runs = {thr: longest_run(vals, thr) for thr in THRESHOLDS}
            if any(r is None for r in runs.values()):
                continue
            n += 1
            for thr in THRESHOLDS:
                hits[thr] += runs[thr] >= N_HOURS
        if n >= 10:
            res[n0.date().isoformat()] = {"miembros": n, **{str(thr): round(hits[thr] / n, 3) for thr in THRESHOLDS}}
    return res


def members(hourly, var):
    """Control (`var`) y miembros perturbados (`var_memberNN`), en una petición de un solo modelo."""
    out = {}
    if isinstance(hourly.get(var), list):
        out["control"] = hourly[var]
    for k, v in hourly.items():
        m = re.fullmatch(re.escape(var) + r"_member(\d+)", k)
        if m and isinstance(v, list):
            out[m.group(1)] = v
    return out


def longest_run(vals, thr):
    if any(v is None for v in vals):
        return None
    best = cur = 0
    for v in vals:
        cur = cur + 1 if v <= thr else 0
        best = max(best, cur)
    return best


def night_starts(times, today):
    stamps = [datetime.fromisoformat(t).replace(tzinfo=UTC) for t in times]
    idx = {s: i for i, s in enumerate(stamps)}
    out = []
    for d in range(NIGHTS):
        n0 = datetime(today.year, today.month, today.day, 17, tzinfo=UTC) + timedelta(days=d)
        if all(n0 + timedelta(hours=k) in idx for k in range(16)):
            out.append((n0, [idx[n0 + timedelta(hours=k)] for k in range(16)]))
    return out


def model_windows(row, z, today):
    """{noche: {umbral: fracción de miembros con racha >= N h}} y nº de miembros válidos."""
    h = row.get("hourly") or {}
    T, D = members(h, "temperature_2m"), members(h, "dew_point_2m")
    p = pressure_hpa_at(z)
    res = {}
    for n0, idxs in night_starts(h.get("time") or [], today):
        hits = {thr: 0 for thr in THRESHOLDS}
        n = 0
        for mid, tser in T.items():
            dser = D.get(mid)
            if dser is None:
                continue
            tw = [wet_bulb_psychro(tser[i], dser[i], p) if tser[i] is not None and dser[i] is not None else None for i in idxs]
            runs = {thr: longest_run(tw, thr) for thr in THRESHOLDS}
            if any(r is None for r in runs.values()):
                continue
            n += 1
            for thr in THRESHOLDS:
                hits[thr] += runs[thr] >= N_HOURS
        if n >= 10:
            res[n0.date().isoformat()] = {"miembros": n, **{str(thr): round(hits[thr] / n, 3) for thr in THRESHOLDS}}
    return res


def combine(per_model):
    """per_model: {modelo: {punto: {noche: {...}}}} → por familia y conjunto uniforme."""
    fam = {}
    for model, pts in per_model.items():
        f = MODELS[model][0]
        for pid, nights in pts.items():
            for night, rec in nights.items():
                fam.setdefault(pid, {}).setdefault(night, {}).setdefault(f, []).append(rec)
    out = {}
    for pid, nights in fam.items():
        for night, fams in nights.items():
            fam_mean = {f: {str(t): round(sum(r[str(t)] for r in recs) / len(recs), 3) for t in THRESHOLDS}
                        for f, recs in fams.items()}
            ens = {str(t): round(sum(v[str(t)] for v in fam_mean.values()) / len(fam_mean), 3) for t in THRESHOLDS}
            out.setdefault(pid, {})[night] = {"familias": fam_mean, "conjunto_uniforme": ens, "n_familias": len(fam_mean)}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--referencia-gradiente-fijo", action="store_true",
                    help="calcula también el método anterior (gradiente fijo de Open-Meteo), solo para comparar")
    a = ap.parse_args(argv)
    now = datetime.now(UTC)
    today = now.date()
    pts = points()
    per_model, status, ref_model = {}, {}, {}
    for model, (family, has_tw, has_prof) in MODELS.items():
        if not has_tw:
            status[model] = {"familia": family, "estado": "SIN_TW", "motivo": "Open-Meteo no sirve Td: no aporta Tw (no es 0)"}
        elif not has_prof:
            status[model] = {"familia": family, "estado": "SIN_PERFIL",
                             "motivo": "Open-Meteo no sirve el perfil 850/700 hPa completo: no aporta (no es 0)"}
        else:
            try:
                cols = fetch_perfil(model)
                per_model[model] = {p["id"]: model_windows_perfil(cols[p["site"]], p["z"], today) for p in pts}
                status[model] = {"familia": family, "estado": "OK", "metodo": "perfil",
                                 "superficie_modelo_m": {k: c.get("elevation") for k, c in cols.items()}}
            except Exception as exc:
                status[model] = {"familia": family, "estado": "UNKNOWN", "motivo": type(exc).__name__}
        if a.referencia_gradiente_fijo and has_tw:
            try:
                rows = fetch(model, pts)
                ref_model[model] = {p["id"]: model_windows(r, p["z"], today) for p, r in zip(pts, rows)}
            except Exception as exc:  # noqa: BLE001
                status.setdefault(model, {})["referencia"] = f"UNKNOWN ({type(exc).__name__})"
    doc = {"emitido_utc": now.isoformat(timespec="minutes"), "clase": "EXPERIMENTAL (sombra)",
           "definicion": f"fracción de miembros con >= {N_HOURS} h seguidas de Tw <= umbral en la noche 17–09 UTC",
           "metodo": "Tw interpolada en el perfil 850/700 hPa de cada miembro (superficie real del modelo)",
           "advertencias": ["fracción cruda de miembros, sin calibrar; no es probabilidad ni aviso",
                            "cota bajo la superficie del modelo o sobre 700 hPa: miembro fuera (UNKNOWN, no 0)",
                            "solo familias con perfil (ECMWF, NCEP); media uniforme por familia, sin pesos verificados"],
           "modelos": status, "puntos": pts, "ventanas": combine(per_model)}
    if ref_model:
        doc["referencia_gradiente_fijo"] = {"nota": "método anterior; no ve inversiones; solo para comparar",
                                            "ventanas": combine(ref_model)}
    a.out.mkdir(parents=True, exist_ok=True)
    f = a.out / f"ventanas-{today.isoformat()}.json"
    f.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f, json.dumps(status, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
