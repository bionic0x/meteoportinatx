"""Compare daily snow detections on fully observed common sinusoidal cells."""
import json
from pathlib import Path
import numpy as np

DAYS = ("2026-01-15", "2026-02-15", "2026-03-15", "2026-04-15")
SENSORS = ("VNP10A1", "MOD10A1", "MYD10A1")
# W, S, E, N. Geographic windows, not ski-area boundaries.
BOXES = {"cerdanya": (1.80, 42.28, 2.04, 42.48),
         "andorra": (1.42, 42.44, 1.80, 42.66),
         "capcir": (1.96, 42.48, 2.22, 42.68)}


def blocks(a, factor):
    h, w = a.shape
    return a.reshape(h//factor, factor, w//factor, factor).transpose(0, 2, 1, 3)


def aggregate(values, origin, factor):
    ndsi, qa, alb = values
    i, j = origin
    if i % factor or j % factor or any(n % factor for n in ndsi.shape):
        raise ValueError("Misaligned crop")
    valid = (ndsi >= 0) & (ndsi <= 100) & np.isin(qa, (0, 1))
    snow = valid & (ndsi > 0)
    full = blocks(valid, factor).all(axis=(2, 3))
    frac = blocks(snow, factor).mean(axis=(2, 3))
    return (i//factor, j//factor), full, np.where(full, frac, np.nan), alb, snow


def compare(grids, box):
    origin, valid = grids[0][:2]
    if any(g[0] != origin or g[1].shape != valid.shape for g in grids):
        raise ValueError("Different grids")
    y, x = np.indices(valid.shape)
    lat = 50 - (origin[0]+y+0.5)/60
    lon = (origin[1]+x+0.5)/60/np.cos(np.deg2rad(lat))
    w, s, e, n = box
    area = (lat >= s) & (lat < n) & (lon >= w) & (lon < e)
    common = area & np.logical_and.reduce([g[1] for g in grids])
    out = {"cells": int(area.sum()), "common": int(common.sum())}
    for name, (_, full, frac, alb, snow) in zip(SENSORS, grids, strict=True):
        row = dict(clear=int((area & full).sum()),
                   detected=float(frac[common].mean()) if common.any() else None)
        if alb is not None:
            inside = np.repeat(np.repeat(common, 4, axis=0), 4, axis=1)
            use = inside & snow & (alb >= 1) & (alb <= 100)
            row.update(albedo_n=int(use.sum()),
                       albedo=float(np.median(alb[use])/100) if use.any() else None)
        out[name] = row
    return out


def run():
    from sat_snow import process
    path = Path("snow-results")
    path.mkdir(exist_ok=True)
    incomplete = False
    for day in DAYS:
        grids, sources = [], {}
        for name, factor in zip(SENSORS, (5, 4, 4), strict=True):
            try:
                meta, data, origin = process(name, day, include_arrays=True)
                grids.append(aggregate(data, origin, factor))
                sources[name] = meta
            except Exception as exc:
                sources[name] = {"error": type(exc).__name__}
                incomplete = True
        regions = {k: compare(grids, box) for k, box in BOXES.items()} if len(grids)==3 else {}
        print("ALP", day, json.dumps(regions or {k:v.get("error") for k,v in sources.items()}))
        (path / (day+".json")).write_text(json.dumps(
            dict(day=day, sources=sources, regions=regions, boxes=BOXES), allow_nan=False))
    if incomplete:
        raise SystemExit(1)


if __name__ == "__main__":
    run()
