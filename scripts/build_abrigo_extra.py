#!/usr/bin/env python3
"""SEPI-GEO-01 (ampliación): abrigo por rumbo de procedencia de las cimas de remonte y de cada muestra de carretera.

Mismo método que la variante V3 de `build_terrain_derivatives.py` (Copernicus GLO-30 nativo reproyectado a UTM 31N
a 30 m, muestreo bilineal y `geo_terrain_core.directional_exposure` con 16 rumbos, 20 km y paso de 90 m), pero solo
para los puntos que GEO-01 no cubre:
  - cimas de referencia para el viento en las líneas de remonte (`CIMAS`, coordenadas de OpenStreetMap);
  - todas las muestras de `carreteras` de `src/pirineo_orografia.json`.
Como control de coherencia recalcula también puntos que sí están en GEO-01 (`CONTROL`) y escribe la diferencia
con la tabla publicada.

Necesita numpy y rasterio (fuera del núcleo y del CI) y las teselas GLO-30 N42/N43 × E001/E002 en
$SEPI_DATA/terrain/glo30 (`fetch_dem_pirineo.py --download`). Escribe docs/datos/sepi-geo01/exposure_extra.csv,
que lee `build_abrigo_sector.py`. Es geometría del relieve, no viento previsto ni medido (HIPÓTESIS sin calibrar).

    SEPI_DATA=$HOME/sepi-data python3 scripts/build_abrigo_extra.py
"""
import csv
import glob
import json
import math
import os
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.merge import merge
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform as warp_transform

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import geo_terrain_core as gt  # noqa: E402

UTM = "EPSG:32631"
NODATA = -32767.0
SECTORES = [k * 22.5 for k in range(16)]
MAX_DIST, STEP, BUFFER_M = 20000.0, 90.0, 22000.0
# Cimas para el viento en las líneas de remonte (OpenStreetMap, nodos natural=peak, consultado el 15-12-2026)
CIMAS = {
    "roc_calma": {"nombre": "Roc de la Calma (Font-Romeu)", "lat": 42.5355366, "lon": 2.0185031, "alt_ref": 2213,
                  "fuente": "OSM natural=peak; cota del plano oficial de Altiservice"},
    "roc_aude": {"nombre": "Roc d'Aude (Les Angles)", "lat": 42.5736774, "lon": 2.0410218, "alt_ref": 2325,
                 "fuente": "OSM natural=peak; cota de remontees-mecaniques.net"},
    "tossa_espiolets": {"nombre": "Tossa dels Espiolets (Grandvalira, El Tarter–Soldeu)", "lat": 42.5545972,
                        "lon": 1.6535877, "alt_ref": 2467, "fuente": "OSM natural=peak y Wikidata"},
}
CONTROL = ("envalira", "est_gv_pas", "est_les_angles", "tossa_alp", "est_font_romeu")


def mosaico(carpeta):
    files = sorted(glob.glob(str(carpeta / "*.tif")))
    if not files:
        raise SystemExit(f"sin teselas GLO-30 en {carpeta}")
    srcs = [rasterio.open(f) for f in files]
    arr, tr = merge(srcs, nodata=NODATA)
    crs = srcs[0].crs
    for s in srcs:
        s.close()
    z = arr[0].astype("float64")
    z[z <= NODATA + 1] = np.nan
    return z, tr, crs


def a_utm(z, tr, crs, lats, lons, dx=30.0):
    xs, ys = warp_transform("EPSG:4326", UTM, lons, lats)
    x0 = math.floor((min(xs) - BUFFER_M) / 90) * 90
    x1 = math.ceil((max(xs) + BUFFER_M) / 90) * 90
    y0 = math.floor((min(ys) - BUFFER_M) / 90) * 90
    y1 = math.ceil((max(ys) + BUFFER_M) / 90) * 90
    nx, ny = int(round((x1 - x0) / dx)), int(round((y1 - y0) / dx))
    dst_tr = from_origin(x0, y1, dx, dx)
    out = np.full((ny, nx), np.nan)
    reproject(np.where(np.isnan(z), NODATA, z), out, src_transform=tr, src_crs=crs, src_nodata=NODATA,
              dst_transform=dst_tr, dst_crs=UTM, dst_nodata=np.nan, resampling=Resampling.bilinear)
    return out, dst_tr, xs, ys


def muestreador(z, tr):
    inv = ~tr

    def f(x, y):
        c, r = inv * (x, y)
        r, c = r - 0.5, c - 0.5
        i, j = int(math.floor(r)), int(math.floor(c))
        if not (0 <= i < z.shape[0] - 1 and 0 <= j < z.shape[1] - 1):
            return None
        ty, tx = r - i, c - j
        v = ((1 - ty) * (1 - tx) * z[i, j] + (1 - ty) * tx * z[i, j + 1]
             + ty * (1 - tx) * z[i + 1, j] + ty * tx * z[i + 1, j + 1])
        return None if math.isnan(v) else float(v)
    return f


def main():
    raw = os.environ.get("SEPI_DATA")
    if not raw or Path(raw).resolve() == REPO or REPO in Path(raw).resolve().parents:
        raise SystemExit("Define SEPI_DATA con una carpeta fuera del repositorio.")
    doc = json.loads((REPO / "src" / "pirineo_orografia.json").read_text(encoding="utf-8"))
    objetivos = [("cima", k, v["lat"], v["lon"]) for k, v in CIMAS.items()]
    for rid, r in doc["carreteras"].items():
        objetivos += [("carretera", f"{rid}#{i}", m["lat"], m["lon"]) for i, m in enumerate(r["muestras"])]
    objetivos += [("control", k, doc["puntos"][k]["lat"], doc["puntos"][k]["lon"]) for k in CONTROL]
    z, tr, crs = mosaico(Path(raw).resolve() / "terrain" / "glo30")
    v3, tr30, xs, ys = a_utm(z, tr, crs, [o[2] for o in objetivos], [o[3] for o in objetivos])
    s = muestreador(v3, tr30)
    filas = []
    for (clase, pid, _, _), x, y in zip(objetivos, xs, ys):
        z0 = s(x, y)
        for sec in SECTORES:
            e = gt.directional_exposure(s, x, y, z0, sec, max_dist=MAX_DIST, step=STEP) if z0 is not None else None
            filas.append({"clase": clase, "punto": pid, "variante": "V3", "sector_procedencia": sec,
                          "z_dem_m": None if z0 is None else round(z0, 1),
                          "angulo_abrigo_grados": None if e is None else round(e["angulo_abrigo_grados"], 3),
                          "barrera_m": None if e is None else round(e["barrera_m"], 3)})
    out = REPO / "docs" / "datos" / "sepi-geo01" / "exposure_extra.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    # Control de coherencia con la tabla V3 publicada
    ref = {}
    with (REPO / "docs" / "datos" / "sepi-geo01" / "exposure_by_sector.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["variante"] == "V3" and r["punto"] in CONTROL and r["angulo_abrigo_grados"]:
                ref[(r["punto"], float(r["sector_procedencia"]))] = float(r["angulo_abrigo_grados"])
    dif = [abs(f["angulo_abrigo_grados"] - ref[(f["punto"], f["sector_procedencia"])]) for f in filas
           if f["clase"] == "control" and f["angulo_abrigo_grados"] is not None and (f["punto"], f["sector_procedencia"]) in ref]
    print(f"{out.relative_to(REPO)}: {len(filas)} filas; control V3 (n={len(dif)}): "
          f"|Δ| medio {sum(dif) / max(1, len(dif)):.3f}°, máximo {max(dif, default=0):.3f}°")


if __name__ == "__main__":
    main()
