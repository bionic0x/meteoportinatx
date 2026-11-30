#!/usr/bin/env python3
"""GEO-01b: índices de cubeta térmica a escala nativa, menos frágiles que el CPI (borrador, sin validar).

    python scripts/geo01b_cubetas.py --dem SEPI_DATA/terrain/glo30_utm31.tif --puntos docs/datos/sepi-geo01/points_comparison.csv --out DIR

GEO-01 mostró que el CPI (área drenada + percentil) es inestable a 30–90 m: depende de si el punto cae junto al
cauce D8 (Llívia 4,8 → 0,0; Das 2,9 → 3,99). Aquí se proponen tres descriptores que **no** dependen del cauce:

1. **Profundidad de depresión respecto al collado de salida** (`depth_to_spill`): con *priority-flood*
   (Barnes et al., 2014) se llena el DEM hasta su punto de derrame; profundidad = cota llenada − cota. Mide
   cuánto aire frío puede acumular la cubeta antes de rebosar por el collado más bajo.
2. **Altura relativa sobre el fondo** (`height_above_floor`): z − mínimo del DEM en un radio R (2, 5 km). Un
   punto en el fondo da ~0; una ladera, cientos de metros. No necesita direcciones de flujo.
3. **Factor de vista del cielo** (`sky_view_factor`): fracción del hemisferio visible, a partir del ángulo de
   horizonte en 8 direcciones hasta una distancia D. Controla el enfriamiento radiativo nocturno.

Ninguno sustituye al CPI del motor: la decisión la toma GEO-03 con observaciones (protocolo sin congelar).
Funciones puras sobre listas de listas (o numpy si está); la lectura de GeoTIFF necesita `rasterio` (opcional).
"""
from __future__ import annotations

import heapq
import math


def priority_flood(dem):
    """DEM llenado sin depresiones (Barnes et al., 2014, variante con heap). None = sin dato (borde abierto)."""
    ny, nx = len(dem), len(dem[0])
    filled = [row[:] for row in dem]
    seen = [[False] * nx for _ in range(ny)]
    heap = []
    for j in range(ny):
        for i in range(nx):
            if dem[j][i] is None:
                seen[j][i] = True
                continue
            edge = j in (0, ny - 1) or i in (0, nx - 1) or any(
                dem[j + dj][i + di] is None for dj, di in ((1, 0), (-1, 0), (0, 1), (0, -1))
                if 0 <= j + dj < ny and 0 <= i + di < nx)
            if edge:
                heapq.heappush(heap, (dem[j][i], j, i))
                seen[j][i] = True
    while heap:
        z, j, i = heapq.heappop(heap)
        for dj in (-1, 0, 1):
            for di in (-1, 0, 1):
                a, b = j + dj, i + di
                if (dj or di) and 0 <= a < ny and 0 <= b < nx and not seen[a][b]:
                    seen[a][b] = True
                    filled[a][b] = max(dem[a][b], z)
                    heapq.heappush(heap, (filled[a][b], a, b))
    return filled


def depth_to_spill(dem, filled=None):
    filled = filled or priority_flood(dem)
    return [[None if z is None else f - z for z, f in zip(rz, rf)] for rz, rf in zip(dem, filled)]


def height_above_floor(dem, j, i, radius_cells):
    """z − mínimo en un disco de `radius_cells` celdas (sin dato si el punto no tiene cota)."""
    z = dem[j][i]
    if z is None:
        return None
    r2 = radius_cells ** 2
    lo = z
    for a in range(max(0, j - radius_cells), min(len(dem), j + radius_cells + 1)):
        for b in range(max(0, i - radius_cells), min(len(dem[0]), i + radius_cells + 1)):
            if (a - j) ** 2 + (b - i) ** 2 <= r2 and dem[a][b] is not None:
                lo = min(lo, dem[a][b])
    return z - lo


def sky_view_factor(dem, j, i, cell_m, max_dist_m, n_dirs=8):
    """SVF ≈ 1 − media(sen² del ángulo de horizonte) sobre `n_dirs` direcciones (Zakšek et al., 2011)."""
    z = dem[j][i]
    if z is None:
        return None
    steps = max(1, int(max_dist_m // cell_m))
    acc = 0.0
    for k in range(n_dirs):
        a = 2 * math.pi * k / n_dirs
        dx, dy = math.cos(a), math.sin(a)
        best = 0.0
        for s in range(1, steps + 1):
            b, c = round(i + dx * s), round(j + dy * s)
            if not (0 <= c < len(dem) and 0 <= b < len(dem[0])):
                break
            zz = dem[c][b]
            if zz is None:
                continue
            best = max(best, math.atan2(zz - z, s * cell_m))
        acc += math.sin(best) ** 2
    return 1 - acc / n_dirs


def describe_point(dem, j, i, cell_m, filled=None):
    """Los tres descriptores para un punto. Unidades: m, m, adimensional."""
    filled = filled or priority_flood(dem)
    return {"profundidad_derrame_m": None if dem[j][i] is None else round(filled[j][i] - dem[j][i], 1),
            "altura_sobre_fondo_2km_m": _r(height_above_floor(dem, j, i, max(1, int(2000 // cell_m)))),
            "altura_sobre_fondo_5km_m": _r(height_above_floor(dem, j, i, max(1, int(5000 // cell_m)))),
            "svf_2km": _r(sky_view_factor(dem, j, i, cell_m, 2000), 3)}


def _r(x, n=1):
    return None if x is None else round(x, n)


def main(argv=None):
    import argparse
    import csv
    import json
    from pathlib import Path
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dem", required=True, type=Path, help="GeoTIFF en UTM (metros); necesita rasterio")
    ap.add_argument("--puntos", required=True, type=Path, help="CSV con id, lat, lon")
    ap.add_argument("--ventana-km", type=float, default=15.0, help="recorte alrededor de cada punto")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    import rasterio
    from rasterio.warp import transform
    rows = list(csv.DictReader(a.puntos.open(encoding="utf-8")))
    out = {}
    with rasterio.open(a.dem) as src:
        cell = abs(src.transform.a)
        half = int(a.ventana_km * 1000 / cell)
        for r in rows:
            xs, ys = transform("EPSG:4326", src.crs, [float(r["lon"])], [float(r["lat"])])
            row, col = src.index(xs[0], ys[0])
            win = rasterio.windows.Window(col - half, row - half, 2 * half + 1, 2 * half + 1)
            arr = src.read(1, window=win, boundless=True, fill_value=src.nodata if src.nodata is not None else -9999)
            nod = src.nodata if src.nodata is not None else -9999
            dem = [[None if (v == nod or v != v) else float(v) for v in line] for line in arr.tolist()]
            out[r["id"]] = describe_point(dem, half, half, cell)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "cubetas_geo01b.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(out)} puntos → {a.out / 'cubetas_geo01b.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
