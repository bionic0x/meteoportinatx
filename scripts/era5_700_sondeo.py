#!/usr/bin/env python3
"""Rumbo y velocidad del viento a 700 hPa de ERA5 sobre el Pirineo oriental, con el formato del sondeo de Barcelona.

Para repetir los contrastes del relieve con un rumbo que no dependa del sondeo de Barcelona (150–250 km). Pide
al CDS u y v a 700 hPa a las 00 y 12 UTC, de noviembre a abril de 2009–10 a 2025–26, en la caja de GEO-07, y
escribe la media vectorial de la caja como {'AAAA-MM-DDTHH': [rumbo °, m/s]}. Es el mismo formato que la caché
del sondeo IGRA2, así que los scripts de contraste lo leen con --sondeos.

Credenciales: las de `cdsapi` (~/.cdsapirc o CDSAPI_URL y CDSAPI_KEY), que define el titular; este script no
las lee ni las escribe. Hay que aceptar en la web del CDS la licencia de «reanalysis-era5-pressure-levels».
Las descargas van a --cache, fuera del repositorio; un fichero ya descargado no se vuelve a pedir.

    python scripts/era5_700_sondeo.py --cache /ruta/fuera/del/repo --out era5_700_pirineo.json
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

AREA = [43.05, 1.20, 42.15, 2.60]            # [N, W, S, E], la caja de scripts/geo07_cds.py
MESES = ("11", "12", "01", "02", "03", "04")


def peticion(y: int, meses: tuple[str, ...] = MESES) -> dict:
    return {"product_type": ["reanalysis"], "variable": ["u_component_of_wind", "v_component_of_wind"],
            "pressure_level": ["700"], "year": [str(y)], "month": list(meses),
            "day": [f"{d:02d}" for d in range(1, 32)], "time": ["00:00", "12:00"], "area": AREA,
            "data_format": "netcdf", "download_format": "unarchived"}


POR_BLOQUE = 4      # temporadas por petición: ~3 700 campos; las 17 temporadas de una vez (~13 400) superan el límite de coste del CDS


def peticion_unica(desde: int, hasta: int) -> dict:
    """Una petición para las temporadas desde..hasta (años desde..hasta+1, los seis meses; se filtra al leer)."""
    r = peticion(desde, MESES)
    r["year"] = [str(y) for y in range(desde, hasta + 2)]
    return r


def bloques(desde: int, hasta: int, n: int = POR_BLOQUE) -> list[tuple[int, int]]:
    return [(y, min(y + n - 1, hasta)) for y in range(desde, hasta + 1, n)]


def peticiones(temporada: int) -> list[tuple[str, dict]]:
    """Dos peticiones por temporada con los meses exactos: noviembre–diciembre de y y enero–abril de y+1."""
    return [(f"{temporada}-11-12", peticion(temporada, ("11", "12"))),
            (f"{temporada + 1}-01-04", peticion(temporada + 1, ("01", "02", "03", "04")))]


def a_sondeo(u: float, v: float) -> list[float]:
    return [round((math.degrees(math.atan2(-u, -v)) % 360.0), 1), round(math.hypot(u, v), 2)]


def lee(nc: Path, temporada: int) -> dict[str, list[float]]:
    import numpy as np
    from netCDF4 import Dataset, num2date
    out = {}
    with Dataset(nc) as ds:
        tname = "valid_time" if "valid_time" in ds.variables else "time"
        tv = ds.variables[tname]
        fechas = num2date(tv[:], tv.units, only_use_cftime_datetimes=False)
        u = np.ma.filled(np.ma.asarray(ds.variables["u"][:], float), np.nan)    # relleno → NaN, no número
        v = np.ma.filled(np.ma.asarray(ds.variables["v"][:], float), np.nan)
        while u.ndim > 3:                                  # quita la dimensión de nivel (uno solo)
            u, v = u[:, 0], v[:, 0]
        for i, f in enumerate(fechas):
            # La petición cubre los dos años; solo se guardan los meses de la temporada (nov–dic de y, ene–abr de y+1).
            if not ((f.year == temporada and f.month >= 11) or (f.year == temporada + 1 and f.month <= 4)):
                continue
            out[f"{f.year:04d}-{f.month:02d}-{f.day:02d}T{f.hour:02d}"] = a_sondeo(float(np.nanmean(u[i])),
                                                                                    float(np.nanmean(v[i])))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--desde", type=int, default=2009)
    ap.add_argument("--hasta", type=int, default=2025, help="temporada inicial de la última (2025 = 2025-26)")
    ap.add_argument("--por-temporada", action="store_true",
                    help="dos peticiones por temporada en vez de bloques de POR_BLOQUE temporadas (más esperas en la cola)")
    a = ap.parse_args()
    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    import cdsapi
    cliente = cdsapi.Client(quiet=True)
    serie = {}
    if not a.por_temporada:
        for y0, y1 in bloques(a.desde, a.hasta):
            nc = cache / f"era5_700_bloque_{y0}-{y1 + 1}.nc"
            if not nc.exists():
                tmp = nc.with_suffix(".part")
                cliente.retrieve("reanalysis-era5-pressure-levels", peticion_unica(y0, y1), str(tmp))
                tmp.rename(nc)
            for y in range(y0, y1 + 1):
                s = lee(nc, y)
                serie.update(s)
                print(f"{y}-{y + 1}: {len(s)} instantes", flush=True)
        Path(a.out).write_text(json.dumps(dict(sorted(serie.items()))), encoding="utf-8")
        print(f"{a.out}: {len(serie)} instantes")
        return
    for y in range(a.desde, a.hasta + 1):
        n = 0
        for nombre, req in peticiones(y):
            nc = cache / f"era5_700_{nombre}.nc"
            if not nc.exists():
                tmp = nc.with_suffix(".part")
                cliente.retrieve("reanalysis-era5-pressure-levels", req, str(tmp))
                tmp.rename(nc)
            s = lee(nc, y)
            serie.update(s)
            n += len(s)
        print(f"{y}-{y + 1}: {n} instantes")
    Path(a.out).write_text(json.dumps(dict(sorted(serie.items()))), encoding="utf-8")
    print(f"{a.out}: {len(serie)} instantes")


if __name__ == "__main__":
    main()
