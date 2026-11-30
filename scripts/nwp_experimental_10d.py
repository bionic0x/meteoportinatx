#!/usr/bin/env python3
"""Previsión EXPERIMENTAL a 10 días: ventanas de producción de nieve por estación de esquí y cota, por familia.

    python scripts/nwp_experimental_10d.py --out docs/datos/nwp-experimental

Qué calcula, para cada estación, cota y noche (17–09 UTC = 18–10 h CET), de D+0 a D+9:
- por modelo: fracción de miembros con una racha continua de **≥ N h** (N = 4) con Tw ≤ −2, −4 y −6 °C;
- por familia (ECMWF = IFS ENS + AIFS ENS; NCEP = GEFS; CMC = GEPS; UKMO = MOGREPS-G): media de sus modelos;
- conjunto: media **uniforme** de las familias presentes esa noche, con el número de familias declarado.

Tw: ecuación psicrométrica (`weather_core.wet_bulb_psychro`) con T y Td del miembro y la presión estándar de la
cota. ICON-EU-EPS y AIGEFS no traen Td en Open-Meteo: no aportan Tw y se declaran como ausentes, no como 0.

**Limitación física principal:** Open-Meteo baja la temperatura a la cota pedida con un gradiente fijo. No
representa inversiones ni la cubeta fría: el valle frío y la ladera templada salen mal justo en las noches que
importan. Es una fracción cruda de miembros, sin calibrar; no es una probabilidad ni un aviso. Experimental y en
sombra: no entra en el motor ni en la web.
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
MODELS = {  # modelo: (familia, aporta Tw)
    "ecmwf_ifs025_ensemble": ("ecmwf", True), "ecmwf_aifs025_ensemble": ("ecmwf", True),
    "ncep_gefs_seamless": ("ncep", True), "ncep_aigefs025": ("ncep", False),
    "dwd_icon_eu_eps": ("dwd", False), "gem_global_ensemble": ("cmc", True),
    "ukmo_global_ensemble_20km": ("ukmo", True),
}
FIELDS = ("temperature_2m", "dew_point_2m", "snowfall")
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
    a = ap.parse_args(argv)
    now = datetime.now(UTC)
    today = now.date()
    pts = points()
    per_model, status = {}, {}
    for model, (family, has_tw) in MODELS.items():
        if not has_tw:
            status[model] = {"familia": family, "estado": "SIN_TW", "motivo": "Open-Meteo no sirve Td: no aporta Tw (no es 0)"}
            continue
        try:
            rows = fetch(model, pts)
            per_model[model] = {p["id"]: model_windows(r, p["z"], today) for p, r in zip(pts, rows)}
            status[model] = {"familia": family, "estado": "OK"}
        except Exception as exc:
            status[model] = {"familia": family, "estado": "UNKNOWN", "motivo": type(exc).__name__}
    doc = {"emitido_utc": now.isoformat(timespec="minutes"), "clase": "EXPERIMENTAL (sombra)",
           "definicion": f"fracción de miembros con >= {N_HOURS} h seguidas de Tw <= umbral en la noche 17–09 UTC",
           "advertencias": ["fracción cruda de miembros, sin calibrar; no es probabilidad ni aviso",
                            "temperatura bajada a cada cota con gradiente fijo (Open-Meteo): no ve inversiones",
                            "media uniforme por familia; no son pesos verificados"],
           "modelos": status, "puntos": pts, "ventanas": combine(per_model)}
    a.out.mkdir(parents=True, exist_ok=True)
    f = a.out / f"ventanas-{today.isoformat()}.json"
    f.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f, json.dumps(status, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
