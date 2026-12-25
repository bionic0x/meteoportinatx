"""Bosque y altitud alrededor de las estaciones altas de la XEMA y en las estaciones de esquí del piloto.

Ventanas de 3 × 3 celdas de unos 280 m, parecidas a un píxel VNP21. No usa ningún dato de la NASA. Necesita rasterio,
numpy y Pillow, que no son dependencias del proyecto: solo hace falta para regenerar nasa-lst-terrain-20261225.json.
Fuentes: relieve ya versionado en lab/terrain (Copernicus DEM GLO-30) y ESA WorldCover 10 m 2021 v200 (CC BY 4.0).
"""
import argparse
import json
import math
from pathlib import Path

import nasa_lst_review as review
import nasa_surface_decode as dec
import provider_nasa_surface as pilot

WEST, SOUTH, EAST, NORTH = .71, 42.10, 2.60, 42.95
DLAT, DLON = .0025, .0035
WORLDCOVER = ("/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
              "ESA_WorldCover_10m_2021_v200_N42E000_Map.tif")
TREE = 10
ROOT = Path(__file__).resolve().parents[1]
ZOOM = 10


def shape():
    return round((NORTH-SOUTH)/DLAT), int((EAST-WEST)/DLON+1e-9)


def tree_percent():
    """Porcentaje de píxeles de 10 m clasificados como bosque en cada celda."""
    import numpy as np
    import rasterio
    from rasterio.windows import Window
    rows, cols = shape()
    out = np.zeros((rows, cols), "u1")
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rasterio.open(WORLDCOVER) as d:
        high, wide = round(DLAT/d.res[0]), round(DLON/d.res[1])
        top, left = round((d.bounds.top-NORTH)/d.res[0]), round((WEST-d.bounds.left)/d.res[1])
        for r in range(0, rows, 40):
            n = min(40, rows-r)
            block = d.read(1, window=Window(left, top+r*high, cols*wide, n*high)) == TREE
            out[r:r+n] = np.rint(100*block.reshape(n, high, cols, wide).mean((1, 3)))
    return out


def relief():
    """Altitud media y orientación sur de cada celda (de −1 a 1: seno de la pendiente por coseno de la orientación al sur)."""
    import numpy as np
    from PIL import Image
    n = 2**ZOOM

    def row_of(lat):
        return (1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n
    x0, x1, y0, y1 = int((WEST+180)/360*n), int((EAST+180)/360*n), int(row_of(NORTH)), int(row_of(SOUTH))
    tiles = [[np.asarray(Image.open(ROOT/f"lab/terrain/data/dem/{ZOOM}/{x}/{y}.png").convert("RGB"), "f8") for x in range(x0, x1+1)]
             for y in range(y0, y1+1)]
    rgb = np.concatenate([np.concatenate(line, 1) for line in tiles])
    z = rgb[..., 0]*256+rgb[..., 1]+rgb[..., 2]/256-32768
    lat = np.degrees(np.arctan(np.sinh(np.pi*(1-2*(y0+(np.arange(z.shape[0])+.5)/256)/n))))
    lon = (x0+(np.arange(z.shape[1])+.5)/256)/n*360-180
    step = 40075016.686/n/256*np.cos(np.radians(lat))[:, None]
    down, right = np.gradient(z)
    down, right = down/step, right/step  # down: lo que sube el terreno al ir hacia el sur
    south = -down/np.sqrt(1+down**2+right**2)
    r = np.floor((NORTH-lat)/DLAT).astype(int)
    c = np.floor((lon-WEST)/DLON).astype(int)
    rows, cols = shape()
    keep = (r[:, None] >= 0) & (r[:, None] < rows) & (c[None] >= 0) & (c[None] < cols)
    cell = (r[:, None]*cols+c[None])[keep]
    count = np.bincount(cell, minlength=rows*cols)
    if (count == 0).any():
        raise ValueError("relief does not cover the area")
    return [(np.bincount(cell, layer[keep], rows*cols)/count).reshape(rows, cols) for layer in (z, south)]


def window(layer, lat, lon):
    r, c = math.floor((NORTH-lat)/DLAT), math.floor((lon-WEST)/DLON)
    rows, cols = shape()
    return float(layer[r-1:r+2, c-1:c+2].mean()) if 1 <= r < rows-1 and 1 <= c < cols-1 else None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    z, tree = relief()[0], tree_percent()
    stations = {}
    for e in sorted(review.ask("yqwd-vj5e", {"$limit": 500}), key=lambda e: e["codi_estacio"]):
        lat, lon = float(e["latitud"]), float(e["longitud"])
        if float(e["altitud"]) >= 1500 and window(z, lat, lon) is not None:
            stations[e["codi_estacio"]] = {"altitude_m": round(float(e["altitud"])), "window_altitude_m": round(window(z, lat, lon)),
                                           "tree_pct": round(window(tree, lat, lon))}
    domains = {}
    for name, ring in pilot.shapes({"domains": {n: pilot.boundary(n)[1] for n in pilot.STATIONS}}).items():
        south, west, north, east = dec.bounds(ring)
        points = [(NORTH-(r+.5)*DLAT, WEST+(c+.5)*DLON) for r in range(shape()[0]) for c in range(shape()[1])]
        inside = [window(tree, y, x) for y, x in points if south <= y <= north and west <= x <= east and dec.contains(ring, y, x)]
        domains[name] = {"cells": len(inside), "mean_tree_pct": round(sum(inside)/len(inside)),
                         "treeless_pct": round(100*sum(v <= 5 for v in inside)/len(inside))}
    a.out.write_text(json.dumps({"schema": "nasa-lst-terrain/1", "window": "3 x 3 celdas de 0,0025 x 0,0035 grados",
                                 "stations": stations, "ski_domains": domains, "attribution": [
                                     "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021), CC BY 4.0",
                                     "Copernicus DEM GLO-30, © DLR e.V. 2010-2014 y © Airbus Defence and Space GmbH 2014-2018, Copernicus (UE/ESA)",
                                     "Límites de estaciones de esquí: © OpenStreetMap contributors, ODbL"]}, indent=1, ensure_ascii=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
