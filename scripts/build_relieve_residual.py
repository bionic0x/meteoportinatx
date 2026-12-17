#!/usr/bin/env python3
"""Relieve residual (DEM − orografía del modelo) y barrera entre punto y nodo del ensemble (EXPERIMENTAL).

Fuera del núcleo (numpy, scipy, rasterio). Escribe en `src/pirineo_orografia.json`, para cada punto y muestra de
carretera:
  - `p_oro_residual_mmh[16]`: Smith y Barstad (mismos parámetros que `build_orografia_pirineo.py`) sobre el relieve que
    el ECMWF IFS ENS 0,25° NO resuelve: DEM (Copernicus GLO-30 promediado a 0,01°) menos la orografía del modelo
    (superficie de los nodos de 0,25° que sirve Open-Meteo, interpolada bilinealmente). El realce residual no vuelve a
    contar la orografía que el modelo ya lleva en su precipitación (doble conteo de la variante A).
  - `barrera_nodos`: para cada uno de los 4 nodos vecinos, cuánto sube el relieve en la recta punto–nodo por encima del
    más alto de los dos extremos (m). Si el nodo que usa el ensemble queda tras una barrera, su precipitación es la de
    otra vertiente (p. ej. Ordino-Arcalís con el nodo del Ariège).
Control: también recalcula Smith–Barstad sobre el DEM completo y lo compara con `p_oro_mmh` (que usa GLO-90 a 0,01°).
Todo es HIPÓTESIS sin calibrar. Uso:

    SEPI_DATA=$HOME/sepi-data python3 scripts/build_relieve_residual.py
"""
import json
import math
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import rasterio
from rasterio.merge import merge

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from build_orografia_pirineo import DIRS, DOMAIN, NM, TAU, U_REF, bilinear, moisture, tau_f  # noqa: E402

JSON = REPO / "src" / "pirineo_orografia.json"
PARAMETROS = ("los de build_orografia_pirineo.py (U = 14 m/s, Cw/Hw por sector, τf por dirección; "
              "recalibración de diciembre de 2026)")
PASO_NODO = 0.25
NODATA = -32767.0


def dem_001(carpeta):
    """GLO-30 promediado en celdas de 0,01° centradas en la malla del motor (lats, lons de DOMAIN)."""
    lats = np.round(np.arange(DOMAIN["lat_s"], DOMAIN["lat_n"] + 1e-9, DOMAIN["step"]), 4)
    lons = np.round(np.arange(DOMAIN["lon_w"], DOMAIN["lon_e"] + 1e-9, DOMAIN["step"]), 4)
    srcs = [rasterio.open(f) for f in sorted(carpeta.glob("*.tif"))]
    h = DOMAIN["step"] / 2
    arr, tr = merge(srcs, bounds=(lons[0] - h, lats[0] - h, lons[-1] + h, lats[-1] + h), nodata=NODATA)
    for s in srcs:
        s.close()
    z = arr[0].astype("float32")
    z[z <= NODATA + 1] = np.nan
    px = round(DOMAIN["step"] / tr.a)                  # píxeles por celda de 0,01°
    ny, nx = len(lats), len(lons)
    z = z[: ny * px, : nx * px].reshape(ny, px, nx, px)
    z01 = np.nanmean(z, axis=(1, 3))[::-1]             # el ráster va de norte a sur; la malla, de sur a norte
    return lats, lons, z01.astype(float)


def orografia_modelo(lats, lons):
    """Superficie del ECMWF IFS ENS 0,25° en los nodos que cubren el dominio (Open-Meteo, elevation=nan)."""
    la = np.arange(math.floor(lats[0] / PASO_NODO) * PASO_NODO, lats[-1] + PASO_NODO + 1e-9, PASO_NODO)
    lo = np.arange(math.floor(lons[0] / PASO_NODO) * PASO_NODO, lons[-1] + PASO_NODO + 1e-9, PASO_NODO)
    nodos = [(round(a, 4), round(b, 4)) for a in la for b in lo]
    q = {"latitude": ",".join(str(n[0]) for n in nodos), "longitude": ",".join(str(n[1]) for n in nodos),
         "elevation": ",".join("nan" for _ in nodos), "models": "ecmwf_ifs025", "hourly": "temperature_2m",
         "forecast_days": 1, "timezone": "GMT"}
    with urllib.request.urlopen("https://ensemble-api.open-meteo.com/v1/ensemble?" + urllib.parse.urlencode(q),
                                timeout=180) as r:
        data = json.loads(r.read())
    zs = np.array([d["elevation"] for d in data], float).reshape(len(la), len(lo))
    return la, lo, zs, {f"{n[0]},{n[1]}": float(z) for n, z in zip(nodos, zs.ravel())}


def interp_malla(la, lo, zs, lats, lons):
    out = np.empty((len(lats), len(lons)))
    for i, a in enumerate(lats):
        for j, b in enumerate(lons):
            out[i, j] = bilinear(la, lo, zs, a, b)
    return out


def sb_con_signo(h, dx, dy, wdir, U, Cw, Hw, pad=60, tf=TAU):
    """Smith–Barstad con la perturbación de relieve con signo (residual), sin el recorte a ≥ 300 m del DEM completo."""
    h = np.pad(np.nan_to_num(h), pad, mode="linear_ramp", end_values=0)
    ny, nx = h.shape
    K, L = np.meshgrid(2 * np.pi * np.fft.fftfreq(nx, dx), 2 * np.pi * np.fft.fftfreq(ny, dy))
    th = math.radians(wdir)
    u, v = -U * math.sin(th), -U * math.cos(th)
    sig = u * K + v * L
    s2 = np.where(sig == 0, 1e-18, sig ** 2)
    m2 = (NM ** 2 - s2) / s2 * (K ** 2 + L ** 2)
    m = np.where(m2 >= 0, np.sign(sig) * np.sqrt(np.abs(m2)), 1j * np.sqrt(np.abs(m2)))
    P = Cw * 1j * sig * np.fft.fft2(h) / ((1 - 1j * m * Hw) * (1 + 1j * sig * TAU) * (1 + 1j * sig * tf))
    return np.clip(np.real(np.fft.ifft2(P))[pad:-pad, pad:-pad] * 3600, 0, None)


def barrera(lats, lons, z, p, nodo, z_nodo, n=120):
    """None si la recta sale del DEM: `bilinear` extrapolaría con el borde y daría una barrera inventada."""
    for la, lo in (p, nodo):
        if not (lats[0] <= la <= lats[-1] and lons[0] <= lo <= lons[-1]):
            return None
    zs = [bilinear(lats, lons, z, p[0] + (nodo[0] - p[0]) * k / n, p[1] + (nodo[1] - p[1]) * k / n) for k in range(n + 1)]
    zs = [x for x in zs if x is not None and not math.isnan(x)]
    if not zs:
        return None
    return max(0.0, max(zs) - max(zs[0], z_nodo))


def vecinos(lat, lon):
    la0, lo0 = math.floor(lat / PASO_NODO) * PASO_NODO, math.floor(lon / PASO_NODO) * PASO_NODO
    return [(round(la0 + i * PASO_NODO, 4), round(lo0 + j * PASO_NODO, 4)) for i in (0, 1) for j in (0, 1)]


def main():
    raw = os.environ.get("SEPI_DATA")
    if not raw or Path(raw).resolve() == REPO or REPO in Path(raw).resolve().parents:
        raise SystemExit("Define SEPI_DATA con una carpeta fuera del repositorio.")
    lats, lons, z = dem_001(Path(raw).resolve() / "terrain" / "glo30")
    la, lo, zs, tabla_nodos = orografia_modelo(lats, lons)
    zmod = interp_malla(la, lo, zs, lats, lons)
    resid = z - zmod
    dx = DOMAIN["step"] * 111320 * math.cos(math.radians(42.5))
    dy = DOMAIN["step"] * 111320
    campos_res, campos_full = [], []
    for d in DIRS:
        cw, hw = moisture(d)
        campos_res.append(sb_con_signo(resid, dx, dy, d, U_REF, cw, hw, tf=tau_f(d)))
        campos_full.append(sb_con_signo(np.clip(z - 300.0, 0, None), dx, dy, d, U_REF, cw, hw, tf=tau_f(d)))
    doc = json.loads(JSON.read_text(encoding="utf-8"))

    def muestra(s):
        p = (s["lat"], s["lon"])
        s["p_oro_residual_mmh"] = [round(bilinear(lats, lons, f, *p), 2) for f in campos_res]
        s["barrera_nodos"] = {}
        for nd in vecinos(*p):
            k = f"{nd[0]},{nd[1]}"
            if k in tabla_nodos:
                b = barrera(lats, lons, z, p, nd, tabla_nodos[k])
                if b is not None:
                    s["barrera_nodos"][k] = round(b)
        return [bilinear(lats, lons, f, *p) for f in campos_full]
    ctrl = []
    for s in doc["puntos"].values():
        if s.get("dominio_relieve") == "oeste":        # fuera de DOMAIN: lo calcula build_orografia_oeste.py
            continue
        full = muestra(s)
        ctrl += [(a, b) for a, b in zip(full, s["p_oro_mmh"]) if a is not None]
    for r in doc["carreteras"].values():
        for s in r["muestras"]:
            muestra(s)
    a = np.array(ctrl)
    corr = float(np.corrcoef(a[:, 0], a[:, 1])[0, 1])
    doc["relieve_residual"] = {
        "dem": "Copernicus GLO-30 promediado a 0,01°", "modelo": "ECMWF IFS ENS 0,25° (superficie de Open-Meteo, elevation=nan)",
        "orografia_modelo_nodos_m": tabla_nodos, "parametros": PARAMETROS,
        "residual_m": {"media": round(float(np.nanmean(resid))), "p5": round(float(np.nanpercentile(resid, 5))),
                       "p95": round(float(np.nanpercentile(resid, 95)))},
        "control_dem_completo": {"correlacion_con_p_oro_mmh": round(corr, 3), "n": len(ctrl),
                                 "nota": "mismo algoritmo con GLO-30 promediado frente a GLO-90 muestreado"},
        "nota": "realce sobre el relieve que el modelo no resuelve; HIPÓTESIS sin calibrar"}
    JSON.write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"relieve residual: {len(doc['puntos'])} puntos; control r = {corr:.3f} (n = {len(ctrl)}); "
          f"residual medio {np.nanmean(resid):.0f} m, p5–p95 {np.nanpercentile(resid, 5):.0f}…{np.nanpercentile(resid, 95):.0f} m")


if __name__ == "__main__":
    main()
