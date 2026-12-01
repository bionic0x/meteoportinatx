#!/usr/bin/env python3
"""GEO-05: cruce de cada activo georreferenciado con el relieve GLO-30 (cota, pendiente, orientación, TPI),
exposición al viento por sector y radiación potencial de cielo despejado con sombreado por horizonte.

    /tmp/ekvenv/bin/python scripts/geo05_relieve.py --dem-dir ~/sepi-data/terrain/derived \
        --entrada docs/datos/innivacion/osm/masella-canones.csv --salida masella-canones-relieve.csv

El núcleo (este módulo) es stdlib: recibe una función z(x, y) en metros UTM 31N. La lectura de rásteres
(rasterio) solo se importa en `main`. Definiciones:
- **Sx (Winstral et al. 2002):** máximo ángulo (grados) hacia el terreno a barlovento hasta DMAX, promediado
  en un abanico de ±15° alrededor de la dirección de procedencia del viento. Sx > 0: abrigado;
  Sx < 0: expuesto. Índice geométrico, no velocidad de viento.
- **Radiación potencial:** irradiancia directa sobre el plano inclinado, en pasos de 10 min, con constante
  solar 1361 W/m² y transmisividad de masa de aire τ = 0,75 (supuesto). Sin componente difusa. Se anula
  cuando el sol queda bajo el horizonte del DEM (radio 5 km). Resultado en MJ/m²/día. Índice comparativo
  entre puntos, no balance energético calibrado.
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path

DIRECCIONES = {"N": 0.0, "NW": 315.0, "W": 270.0, "S": 180.0}  # procedencia del viento
TAU = 0.75
S0 = 1361.0


def sx(zfun, x, y, z0, desde_deg, dmax=300.0, paso=30.0, abanico=15.0, n=7):
    """Índice de Winstral; None si el barlovento sale del DEM (UNKNOWN, no cero)."""
    vals = []
    for k in range(n):
        az = math.radians(desde_deg - abanico + 2 * abanico * k / (n - 1))
        mejor = -90.0
        d = paso
        while d <= dmax:
            z = zfun(x + d * math.sin(az), y + d * math.cos(az))
            if z is None:
                return None
            mejor = max(mejor, math.degrees(math.atan2(z - z0, d)))
            d += paso
        vals.append(mejor)
    return sum(vals) / len(vals)


def horizonte(zfun, x, y, z0, az_deg, dmax=5000.0, paso=90.0):
    az = math.radians(az_deg)
    mejor = 0.0
    d = paso
    while d <= dmax:
        z = zfun(x + d * math.sin(az), y + d * math.cos(az))
        if z is not None:
            mejor = max(mejor, math.degrees(math.atan2(z - z0, d)))
        d += paso * (1 if d < 1000 else 2)
    return mejor


def sol(lat_deg, dia_anyo, hora_solar):
    """Elevación y azimut (grados, azimut desde N en sentido horario) con declinación de Cooper."""
    dec = math.radians(23.45 * math.sin(math.radians(360.0 * (284 + dia_anyo) / 365.0)))
    lat = math.radians(lat_deg)
    h = math.radians(15.0 * (hora_solar - 12.0))
    sin_el = math.sin(lat) * math.sin(dec) + math.cos(lat) * math.cos(dec) * math.cos(h)
    el = math.asin(max(-1.0, min(1.0, sin_el)))
    cos_az = (math.sin(dec) - math.sin(el) * math.sin(lat)) / (math.cos(el) * math.cos(lat) + 1e-12)
    az = math.degrees(math.acos(max(-1.0, min(1.0, cos_az))))
    if h > 0:
        az = 360.0 - az
    return math.degrees(el), az


def radiacion_potencial(lat_deg, pendiente_deg, orientacion_deg, dia_anyo, hfun=None, paso_min=10):
    """MJ/m²/día de directa sobre el plano; hfun(az) -> ángulo de horizonte (grados) o None."""
    b = math.radians(pendiente_deg)
    asp = math.radians(orientacion_deg)
    total = 0.0
    t = 0.0
    while t < 24.0:
        el, az = sol(lat_deg, dia_anyo, t)
        if el > 0 and (hfun is None or el > hfun(az)):
            zen = math.radians(90.0 - el)
            m = 1.0 / (math.cos(zen) + 0.50572 * (96.07995 - math.degrees(zen)) ** -1.6364)
            dn = S0 * TAU ** m
            cos_i = math.cos(zen) * math.cos(b) + math.sin(zen) * math.sin(b) * math.cos(math.radians(az) - asp)
            total += max(0.0, cos_i) * dn * paso_min * 60.0
        t += paso_min / 60.0
    return total / 1e6


def main(argv=None):  # pragma: no cover - requiere rasterio y el DEM local
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dem-dir", required=True)
    ap.add_argument("--entrada", nargs="+", required=True)
    ap.add_argument("--salida-dir", required=True)
    a = ap.parse_args(argv)
    import rasterio
    from rasterio.warp import transform as rtransform
    d = Path(a.dem_dir).expanduser()
    capas = {k: rasterio.open(d / f"V3_{k}.tif") for k in ("z", "pendiente", "orientacion", "tpi_1000m")}
    zr = capas["z"]
    zarr = zr.read(1)
    arrs = {k: r.read(1) for k, r in capas.items()}

    def idx(x, y):
        row, col = zr.index(x, y)
        if 0 <= row < zarr.shape[0] and 0 <= col < zarr.shape[1]:
            return row, col
        return None

    def zfun(x, y):
        rc = idx(x, y)
        if rc is None:
            return None
        v = float(zarr[rc])
        return None if math.isnan(v) else v

    out_dir = Path(a.salida_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for ent in a.entrada:
        rows = list(csv.DictReader(open(ent, encoding="utf-8")))
        if not rows:
            continue
        xs, ys = rtransform("EPSG:4326", zr.crs, [float(r["lon"]) for r in rows], [float(r["lat"]) for r in rows])
        for r, x, y in zip(rows, xs, ys):
            rc = idx(x, y)
            vals = {k: (float(arrs[k][rc]) if rc is not None else float("nan")) for k in arrs}
            ok = rc is not None and not math.isnan(vals["z"])
            for k, v in vals.items():
                r[f"dem_{k}"] = round(v, 1) if ok and not math.isnan(v) else "UNKNOWN"
            for nom, ddeg in DIRECCIONES.items():
                s = sx(zfun, x, y, vals["z"], ddeg) if ok else None
                r[f"sx_{nom}"] = round(s, 1) if s is not None else "UNKNOWN"
            if ok and not math.isnan(vals["pendiente"]) and not math.isnan(vals["orientacion"]):
                cache = {}

                def hfun(az, x=x, y=y, z0=vals["z"]):
                    k = int(az // 10) * 10
                    if k not in cache:
                        cache[k] = horizonte(zfun, x, y, z0, k + 5)
                    return cache[k]
                lat = float(r["lat"])
                for et, dia in (("30nov", 334), ("21dic", 355)):
                    r[f"rad_pot_{et}_MJm2"] = round(radiacion_potencial(lat, vals["pendiente"], vals["orientacion"],
                                                                        dia, hfun), 2)
            else:
                r["rad_pot_30nov_MJm2"] = r["rad_pot_21dic_MJm2"] = "UNKNOWN"
        dest = out_dir / (Path(ent).stem + "-relieve.csv")
        with dest.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(dest, len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
