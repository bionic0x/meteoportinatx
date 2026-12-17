#!/usr/bin/env python3
"""ASI-01: campos atmosféricos 2D y perfiles verticales para el laboratorio v0.7 (Atmospheric Spatial Intelligence).

    python scripts/atmos_fields.py --out lab/v07/datos/campos.json [--modelo icon_eu] [--horas 48]

Genera un único JSON compacto con tres bloques (todo de **un mismo modelo y emisión**, declarados):

1. **Rejilla de mesoescala** (dominio publicado del Pirineo oriental, paso 0,04° ≈ 4 km): cota del modelo,
   T y Td a 2 m, **Tw** (psicrométrica a la presión estándar de esa cota), viento y racha a 10 m, precipitación,
   nieve e isocero. Es la base del mapa 2D, del relieve y de las flechas de viento.
2. **Rejilla sinóptica** (40–45 N, 3 W–5 E, paso 0,5°): T, HR, viento y geopotencial en 850 hPa y presión a nivel
   del mar. Con ellos se derivan **θe (850 hPa)**, su gradiente (K/100 km) y el **parámetro de frente térmico
   (TFP)**. La máscara de «zona frontal» es un **diagnóstico** objetivo (|∇θe| ≥ 3 K/100 km, TFP ≥ 0 y máximo
   local de |∇θe| en la dirección del gradiente), no un análisis frontal oficial. Donde el terreno del modelo
   supera 1300 m, 850 hPa es extrapolado: sin dato y nunca frente.
3. **Perfiles verticales** a lo largo del corte Andorra → Cerdanya (13 puntos): T, HR, viento y altura en
   1000–500 hPa. Son la base del corte vertical y de la atmósfera 3D.

Cada 3 h hasta `--horas`. Un valor ausente es `null`, nunca 0. Uso no comercial de Open-Meteo (CC BY 4.0), con
pausas entre peticiones. Experimental: no entra en el motor ni en la web publicada.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from weather_core import pressure_hpa_at, wet_bulb_psychro  # noqa: E402

UTC = timezone.utc
API = "https://api.open-meteo.com/v1/forecast"
MESO_BOX = (42.24, 42.84, 1.36, 2.26)          # caja publicada (core.box) con ~4 km de margen
MESO_STEP = 0.04
SYN_BOX = (40.0, 45.0, -3.0, 5.0)
SYN_STEP = 0.5
LEVELS = (1000, 925, 850, 800, 750, 700, 650, 600, 550, 500)
MESO_VARS = ("temperature_2m", "dew_point_2m", "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m",
             "precipitation", "snowfall", "freezing_level_height")
SYN_VARS = ("temperature_850hPa", "relative_humidity_850hPa", "wind_speed_850hPa", "wind_direction_850hPa",
            "geopotential_height_850hPa", "pressure_msl")
PROF_VARS = tuple(f"{v}_{p}hPa" for p in LEVELS for v in
                  ("temperature", "relative_humidity", "wind_speed", "wind_direction", "geopotential_height"))
FRONT_GRAD = 3.0      # K/100 km — umbral propuesto, sin calibrar
Z850_MAX = 1300.0     # m: por encima, 850 hPa queda dentro o muy cerca del terreno (valor extrapolado)
PAUSE_S = 3.0


# --- física ----------------------------------------------------------------------------------------------------
def theta_e(t_c, rh, p_hpa):
    """θe (K) de Bolton (1980) a partir de T (°C), HR (%) y presión (hPa). None si falta algo."""
    if t_c is None or rh is None or p_hpa is None or rh <= 0:
        return None
    tk = t_c + 273.15
    es = 6.112 * math.exp(17.67 * t_c / (t_c + 243.5))
    e = min(rh, 100) / 100 * es
    r = 0.622 * e / (p_hpa - e)
    tl = 2840 / (3.5 * math.log(tk) - math.log(e) - 4.805) + 55
    th = tk * (1000 / p_hpa) ** (0.2854 * (1 - 0.28 * r))
    return th * math.exp((3.376 / tl - 0.00254) * r * 1000 * (1 + 0.81 * r))


def gradient(field, lats, lons):
    """∂f/∂x y ∂f/∂y (unidades/100 km) por diferencias centradas; bordes y huecos → None."""
    ny, nx = len(lats), len(lons)
    gx = [[None] * nx for _ in range(ny)]
    gy = [[None] * nx for _ in range(ny)]
    for j in range(1, ny - 1):
        dy = 111.2 * (lats[j + 1] - lats[j - 1]) / 100
        for i in range(1, nx - 1):
            dx = 111.2 * math.cos(math.radians(lats[j])) * (lons[i + 1] - lons[i - 1]) / 100
            a, b, c, d = field[j][i + 1], field[j][i - 1], field[j + 1][i], field[j - 1][i]
            if None not in (a, b):
                gx[j][i] = (a - b) / dx
            if None not in (c, d):
                gy[j][i] = (c - d) / dy
    return gx, gy


def front_diagnostic(te, lats, lons):
    """|∇θe| (K/100 km), TFP = −∇|∇θe|·(∇θe/|∇θe|) y máscara de zona frontal (diagnóstico)."""
    # Filtro binomial de 3×3 sin rellenar celdas ocultas ni crear puentes sobre el relieve.
    def smooth(j, i):
        if te[j][i] is None:
            return None
        pairs = [(te[y][x], (2 if y == j else 1) * (2 if x == i else 1))
                 for y in range(max(0, j - 1), min(len(lats), j + 2))
                 for x in range(max(0, i - 1), min(len(lons), i + 2)) if te[y][x] is not None]
        return sum(v * w for v, w in pairs) / sum(w for _, w in pairs)

    filtered = [[smooth(j, i) for i in range(len(lons))] for j in range(len(lats))]
    gx, gy = gradient(filtered, lats, lons)
    ny, nx = len(lats), len(lons)
    mag = [[None if te[j][i] is None or gx[j][i] is None or gy[j][i] is None else math.hypot(gx[j][i], gy[j][i]) for i in range(nx)]
           for j in range(ny)]
    mx, my = gradient(mag, lats, lons)
    tfp = [[None] * nx for _ in range(ny)]
    mask = [[0] * nx for _ in range(ny)]
    for j in range(ny):
        for i in range(nx):
            m = mag[j][i]
            if m in (None, 0) or mx[j][i] is None or my[j][i] is None:
                continue
            tfp[j][i] = -(mx[j][i] * gx[j][i] + my[j][i] * gy[j][i]) / m
            if m < FRONT_GRAD or tfp[j][i] < 0:
                continue
            # máximo local de |∇θe| en la dirección del gradiente (la «línea» del frente, no toda la banda)
            di, dj = round(gx[j][i] / m), round(gy[j][i] / m)
            nb = [mag[j + s * dj][i + s * di] for s in (1, -1) if 0 <= j + s * dj < ny and 0 <= i + s * di < nx]
            mask[j][i] = int(all(v is None or m >= v for v in nb))
    # Exigir al menos otra celda candidata contigua. No unir grupos separados.
    for j, i in [(y, x) for y in range(ny) for x in range(nx) if mask[y][x]]:
        if not any(mask[y][x] for y in range(max(0, j - 1), min(ny, j + 2))
                   for x in range(max(0, i - 1), min(nx, i + 2)) if (y, x) != (j, i)):
            mask[j][i] = 0
    return mag, tfp, mask


# --- rejillas y peticiones ----------------------------------------------------------------------------------------
def axis(lo, hi, step):
    n = int(round((hi - lo) / step)) + 1
    return [round(lo + k * step, 4) for k in range(n)]


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "MeteoPortinatx-ASI01/0.1 (+research; noncommercial)"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read(40_000_000))


def fetch_points(coords, variables, model, hours, get=_get, sleep=time.sleep, chunk=100, elevation=None, start=None):
    """Lista de respuestas (una por punto) en el orden de `coords`, en bloques de `chunk` puntos."""
    out = []
    for k in range(0, len(coords), chunk):
        part = coords[k:k + chunk]
        q = {"latitude": ",".join(f"{a:.4f}" for a, _ in part), "longitude": ",".join(f"{b:.4f}" for _, b in part),
             "hourly": ",".join(variables), "models": model, "forecast_hours": hours, "timezone": "UTC"}
        if start is not None:
            del q["forecast_hours"]
            q["start_hour"] = start.strftime("%Y-%m-%dT%H:00")
            q["end_hour"] = (start + timedelta(hours=hours - 1)).strftime("%Y-%m-%dT%H:00")
        if elevation is not None:
            q["elevation"] = ",".join(map(str, elevation[k:k + chunk]))
        sleep(PAUSE_S)
        res = get(API + "?" + urllib.parse.urlencode(q))
        res = res if isinstance(res, list) else [res]
        if len(res) != len(part):
            raise ValueError(f"{len(res)} respuestas para {len(part)} puntos")
        if start is not None:
            expected = [(start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:00") for i in range(hours)]
            if any(row["hourly"]["time"] != expected for row in res):
                raise ValueError("Horas incompatibles con la consulta UTC")
        out += res
    return out


def _r(x, n=1):
    return None if x is None else round(x, n)


def build_grid(lats, lons, rows, variables, every=3):
    """Ordena las respuestas en [tiempo][j][i] por variable; cota del modelo en [j][i]."""
    nx = len(lons)
    times = rows[0]["hourly"]["time"]
    keep = [k for k in range(len(times)) if k % every == 0]
    elev = [[rows[j * nx + i].get("elevation") for i in range(nx)] for j in range(len(lats))]
    fields = {v: [[[_r(rows[j * nx + i]["hourly"].get(v, [None] * len(times))[k], 2) for i in range(nx)]
                   for j in range(len(lats))] for k in keep] for v in variables}
    return {"lats": lats, "lons": lons, "tiempos": [times[k] for k in keep], "cota_modelo_m": elev, "campos": fields}


def derive_meso(grid):
    t, td, el = grid["campos"]["temperature_2m"], grid["campos"]["dew_point_2m"], grid["cota_modelo_m"]
    tw = []
    for tt, dd in zip(t, td):
        tw.append([[_r(wet_bulb_psychro(a, b, pressure_hpa_at(z))) if None not in (a, b, z) else None
                    for a, b, z in zip(ra, rb, rz)] for ra, rb, rz in zip(tt, dd, el)])
    grid["campos"]["tw_2m"] = tw
    return grid


def derive_syn(grid):
    """θe y diagnóstico frontal. Donde el terreno del modelo supera Z850_MAX, 850 hPa es extrapolado: θe = None
    (bajo el terreno) y la celda no puede ser zona frontal. Se publica la máscara `bajo_terreno_850`."""
    lats, lons = grid["lats"], grid["lons"]
    under = [[1 if (z is not None and z > Z850_MAX) else 0 for z in row] for row in grid["cota_modelo_m"]]
    grid["bajo_terreno_850"] = under
    te_all, mag_all, tfp_all, mask_all = [], [], [], []
    for tt, rr in zip(grid["campos"]["temperature_850hPa"], grid["campos"]["relative_humidity_850hPa"]):
        te = [[None if u else theta_e(a, b, 850) for a, b, u in zip(ra, rb, ru)] for ra, rb, ru in zip(tt, rr, under)]
        mag, tfp, mask = front_diagnostic(te, lats, lons)
        te_all.append([[_r(x) for x in row] for row in te])
        mag_all.append([[_r(x, 2) for x in row] for row in mag])
        tfp_all.append([[_r(x, 3) for x in row] for row in tfp])
        mask_all.append(mask)
    grid["campos"].update({"theta_e_850": te_all, "grad_theta_e_850": mag_all, "tfp_850": tfp_all,
                           "zona_frontal": mask_all})
    return grid


def build_profiles(points, rows, every=3):
    times = rows[0]["hourly"]["time"]
    keep = [k for k in range(len(times)) if k % every == 0]
    prof = {v: [] for v in ("t_c", "hr", "z_m", "viento_kmh", "dir")}
    key = {"t_c": "temperature", "hr": "relative_humidity", "z_m": "geopotential_height", "viento_kmh": "wind_speed",
           "dir": "wind_direction"}
    for k in keep:
        for out_name, var in key.items():
            prof[out_name].append([[_r(r["hourly"].get(f"{var}_{p}hPa", [None] * len(times))[k])
                                    for p in LEVELS] for r in rows])
    return {"puntos": [p["id"] for p in points], "nombres": [p["nombre"] for p in points],
            "lat": [p["lat"] for p in points], "lon": [p["lon"] for p in points],
            "cota_terreno_m": [r.get("elevation") for r in rows], "niveles_hpa": list(LEVELS),
            "tiempos": [times[k] for k in keep], **prof}


def run(model="icon_eu", hours=48, get=_get, sleep=time.sleep, meso_step=MESO_STEP,
        start=None, on_block=None, on_error=None, on_surface=None):
    import pirineo as pr
    meso_lat, meso_lon = axis(MESO_BOX[0], MESO_BOX[1], meso_step), axis(MESO_BOX[2], MESO_BOX[3], meso_step)
    syn_lat, syn_lon = axis(SYN_BOX[0], SYN_BOX[1], SYN_STEP), axis(SYN_BOX[2], SYN_BOX[3], SYN_STEP)
    pois = {p[0]: {"id": p[0], "nombre": p[1], "lat": p[2], "lon": p[3]} for p in pr.POIS}
    cut = [pois[c] for c in pr.CORTE if c in pois]
    result = {"version": "asi-01/0.3", "modelo": model, "generado_utc": datetime.now(UTC).isoformat(timespec="seconds"),
              "fuente": "Open-Meteo (CC BY 4.0), uso no comercial", "nota": "Experimental; diagnóstico, no aviso ni análisis oficial.",
              "umbral_frente_k_100km": FRONT_GRAD}
    blocks = [
        ("perfiles", [(p["lat"], p["lon"]) for p in cut], PROF_VARS, lambda rows: build_profiles(cut, rows)),
        ("meso", [(a, b) for a in meso_lat for b in meso_lon], MESO_VARS,
         lambda rows: derive_meso(build_grid(meso_lat, meso_lon, rows, MESO_VARS))),
        ("sinoptica", [(a, b) for a in syn_lat for b in syn_lon], SYN_VARS,
         lambda rows: derive_syn(build_grid(syn_lat, syn_lon, rows, SYN_VARS))),
    ]
    times = None
    for name, coords, variables, transform in blocks:
        try:
            rows = fetch_points(coords, variables, model, hours, get, sleep, start=start)
            axis_hours = rows[0]["hourly"]["time"]
            if not axis_hours or (times is not None and axis_hours != times) or any(
                    r["hourly"]["time"] != axis_hours for r in rows):
                raise ValueError("Horas incompatibles entre campos y perfiles")
            result[name] = transform(rows)
            times = axis_hours
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError) as exc:
            if on_error is None:
                raise
            on_error(name, exc)
            continue
        if on_block is not None:
            on_block(result)
        if name == "meso" and on_surface is not None:
            on_surface(rows, meso_lat, meso_lon)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--modelo", default="icon_eu")
    ap.add_argument("--horas", type=int, default=48)
    a = ap.parse_args(argv)
    data = run(a.modelo, a.horas)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    m = data["meso"]
    print(f"{a.out}: meso {len(m['lats'])}×{len(m['lons'])}, sinóptica {len(data['sinoptica']['lats'])}×"
          f"{len(data['sinoptica']['lons'])}, perfiles {len(data['perfiles']['puntos'])}, "
          f"{len(m['tiempos'])} tiempos, {a.out.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
