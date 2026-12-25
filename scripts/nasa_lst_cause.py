"""¿Bosque, altitud o marca de nube? Contraste píxel a píxel del calor de VNP21 en el Pirineo. Experimental.

Lee de Drive los originales ya archivados de las pasadas con cielo claro y nieve en fusión. No descarga nada de la NASA
ni escribe en Drive. El protocolo, las pasadas y las huellas están fijados en nasa-lst-cause-20261225.json antes de
abrir ningún píxel de fuera de las estaciones. Las fechas ya se habían usado: explica, no valida.
"""
import argparse
import hashlib
import json
import os
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import fmean, median, stdev

import build_lst_terrain as terrain
import nasa_lst_review as review
import nasa_lst_snow as snow
import nasa_lst_trial as trial
import nasa_surface_decode as dec
import provider_public_native as public

MANIFEST = trial.pilot.ROOT / "docs/datos/geo-obs/nasa-lst-cause-20261225.json"
PROTOCOL = {
    "passes": "cielo claro en Z3, Z9 y ZC; aire mediano de 4 °C o más y al menos 3 estaciones con 300 mm o más, desde 2000 m",
    "pixels": "limpios o dudosos con temperatura, entre 2000 y 2400 m de altitud media en su ventana de unos 850 m",
    "bands_m": [2000, 2100, 2200, 2300, 2400], "treeless_pct": 5, "forest_pct": 25, "min_pixels": 10, "min_passes": 6,
    "contrasts": {
        "FOREST": "con bosque menos sin bosque, de 2200 a 2400 m, a igual franja de 100 m, orientación norte o sur y marca",
        "ALTITUDE": "sin bosque: 2000-2200 m menos 2200-2400 m, a igual orientación y marca",
        "FLAG": "dudosos menos limpios, a igual franja, orientación y bosque"},
    "estimate": ("diferencia de medianas en cada casilla; solo casillas con 10 píxeles por lado en 6 pasadas o más; "
                 "media por pasada e intervalo t al 90 % entre pasadas"),
    "reading": {"RELEVANT": "intervalo entero por encima de +1 °C", "OPPOSITE": "intervalo entero por debajo de −1 °C", "SMALL": "intervalo entero dentro de ±1 °C",
                "UNDETERMINED": "cualquier otro caso o menos de 6 pasadas"},
    "caveat": "la nieve de cada píxel no se mide: un bosque «pequeño» no lo descarta y una altitud «relevante» puede ser falta de nieve",
    "relevant_c": 1.0}
T95 = {**trial.T95, 13: 1.782, 14: 1.771, 15: 1.761, 16: 1.753, 17: 1.746, 18: 1.740, 19: 1.734, 20: 1.729}


def grid_sha(layers):
    """Huella de las tres capas redondeadas: la capa se regenera en cada ejecución y debe ser la congelada."""
    import numpy as np
    z, south, tree = layers
    h = hashlib.sha256()
    for a in (np.rint(z).astype("<i2"), np.rint(100*south).astype("<i2"), tree.astype("<i2")):
        h.update(a.tobytes())
    return h.hexdigest()


def grid():
    z, south = terrain.relief()
    return z, south, terrain.tree_percent()


def smooth(layer):
    """Media de 3 × 3 celdas; el borde queda sin dato."""
    import numpy as np
    out = np.full(layer.shape, np.nan)
    a = layer.astype("f8")
    out[1:-1, 1:-1] = sum(a[1+i:a.shape[0]-1+i, 1+j:a.shape[1]-1+j] for i in (-1, 0, 1) for j in (-1, 0, 1))/9
    return out


def extract(layers, windows):
    """[(franja, sur, bosque, marca, °C)] de los píxeles que entran en el contraste."""
    import numpy as np
    z, south, tree = windows
    lat, lon = layers["latitude"], layers["longitude"]
    inside = (lat < terrain.NORTH) & (lat > terrain.SOUTH) & (lon > terrain.WEST) & (lon < terrain.EAST)
    low, high, out = PROTOCOL["bands_m"][0], PROTOCOL["bands_m"][-1], []
    for r, c in np.argwhere(inside).tolist():
        cell = int((terrain.NORTH-float(lat[r, c]))/terrain.DLAT), int((float(lon[r, c])-terrain.WEST)/terrain.DLON)
        if cell[0] >= z.shape[0] or cell[1] >= z.shape[1] or not low <= z[cell] < high:
            continue
        value = dec.scaled(layers["LST"][r, c], dec.LST_LAYERS["LST"])
        kind, wood = review.klass(layers["QC"][r, c], value), float(tree[cell])
        cover = "TREELESS" if wood <= PROTOCOL["treeless_pct"] else "FOREST" if wood >= PROTOCOL["forest_pct"] else None
        if kind in ("CLEAN", "NEAR") and cover:
            out.append((int((z[cell]-low)//100), bool(south[cell] >= 0), cover, kind, value-273.15))
    return out


def cells(pixels, name):
    """{casilla: (diferencia de medianas, n sin el factor, n con él)} de una pasada; cada casilla iguala lo que sí se conoce."""
    out = {}
    for band, sunny, cover, kind, lst in pixels:
        where = f"{PROTOCOL['bands_m'][band]} {'sur' if sunny else 'norte'}"
        if name == "FOREST" and band >= 2:
            key, side = f"{where} {kind}", int(cover == "FOREST")
        elif name == "FLAG":
            key, side = f"{where} {cover}", int(kind == "NEAR")
        elif name == "ALTITUDE" and cover == "TREELESS":
            key, side = f"{'sur' if sunny else 'norte'} {kind}", int(band < 2)
        else:
            continue
        out.setdefault(key, ([], []))[side].append(lst)
    return {k: (round(median(b)-median(a), 2), len(a), len(b)) for k, (a, b) in sorted(out.items())
            if min(len(a), len(b)) >= PROTOCOL["min_pixels"]}


def contrast(by_pass, name):
    """Solo casillas con datos en 6 pasadas o más: limita, sin eliminarlo, que la media cambie de composición."""
    table = {d: cells(p, name) for d, p in by_pass.items()}
    count = Counter(k for t in table.values() for k in t)
    used = sorted(k for k, v in count.items() if v >= PROTOCOL["min_passes"])
    means = {d: round(fmean(t[k][0] for k in used if k in t), 2) for d, t in table.items() if any(k in t for k in used)}
    return {**reading(list(means.values())), "used_cells": used, "per_pass": means, "cells": table}


def reading(values):
    if not PROTOCOL["min_passes"] <= len(values) <= max(T95):
        return {"passes": len(values), "mean_c": None, "interval90_c": None, "reading": "UNDETERMINED"}
    half, mean, limit = T95[len(values)]*stdev(values)/len(values)**.5, fmean(values), PROTOCOL["relevant_c"]
    low, high = mean-half, mean+half
    return {"passes": len(values), "mean_c": round(mean, 2), "interval90_c": [round(low, 2), round(high, 2)],
            "reading": "RELEVANT" if low > limit else "OPPOSITE" if high < -limit else
            "SMALL" if -limit <= low and high <= limit else "UNDETERMINED"}


def analyse(by_pass):
    groups = {}
    for cover in ("TREELESS", "FOREST"):
        for half, bands in (("2000-2200", (0, 1)), ("2200-2400", (2, 3))):
            for kind in ("CLEAN", "NEAR"):
                v = [x[4] for p in by_pass.values() for x in p if x[2] == cover and x[0] in bands and x[3] == kind]
                groups[f"{cover} {half} {kind}"] = {"n": len(v), "median_c": round(median(v), 1),
                                                    "above_2c_pct": round(100*sum(x > 2 for x in v)/len(v))} if v else {"n": 0}
    return {"contrasts": {name: contrast(by_pass, name) for name in PROTOCOL["contrasts"]}, "groups": groups}


def eligible(stations, ground, altitude):
    """Cielo claro en las tres estaciones, aire templado y nieve profunda en al menos tres, desde 2000 m."""
    high = [i for i, a in altitude.items() if a >= PROTOCOL["bands_m"][0]]
    air = [ground[i, "32"] for i in high if (i, "32") in ground]
    return ({p["id"] for p in stations if trial.is_clear(p)} >= set(trial.HIGH) and bool(air)
            and median(air) >= snow.RULE["melt_air_c"] and sum(ground.get((i, "38"), 0) >= snow.RULE["snow_mm"] for i in high) >= 3)


def freeze(receipt):
    """Elige las pasadas entre las veinte archivadas solo con medidas en tierra."""
    old = review.with_stations(json.loads(review.MANIFEST.read_bytes())["granules"])
    new = review.with_stations(trial.load()["selection"]["dates"])
    rows = [(g["overpass_utc"], review.original_path(g), g["sha256"], g["stations"]) for g in old]
    for g, sha in zip(new, receipt["originals_sha256"], strict=True):
        e = g["granules"]["VNP21"]
        rows.append((g["overpass_utc"], f"{trial.pilot.PREFIX}{trial.SELECTION_SHA256}/{e['granule_id']}/{e['name']}", sha, g["stations"]))
    altitude = {e["codi_estacio"]: float(e["altitud"]) for e in review.ask("yqwd-vj5e", {"$limit": 500})}
    return {"schema": "nasa-lst-cause/1", "protocol": PROTOCOL, "terrain_sha256": grid_sha(grid()), "passes": [
        {"overpass_utc": when, "path": path, "sha256": sha} for when, path, sha, stations in sorted(rows, key=lambda r: r[0])
        if eligible(stations, snow.snow_and_air(datetime.fromisoformat(when)), altitude)]}


def load():
    doc = json.loads(MANIFEST.read_bytes())
    if doc["schema"] != "nasa-lst-cause/1" or doc["protocol"] != PROTOCOL:
        raise ValueError("protocol changed after freezing")
    return doc


def run(doc, read, layers=None, reader=review.read_layers):
    layers = layers or grid()
    if grid_sha(layers) != doc["terrain_sha256"]:
        raise ValueError("terrain differs from the frozen one")
    windows, by_pass = [smooth(x) for x in layers], {}
    for g in doc["passes"]:
        raw = read(g["path"])
        if public.sha(raw) != g["sha256"]:
            raise ValueError("archived original differs")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/Path(g["path"]).name
            path.write_bytes(raw)
            by_pass[g["overpass_utc"][:10]] = extract(reader(path), windows)
    return analyse(by_pass)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--freeze", type=Path, help="recibo lst-trial.json: escribe el manifiesto en vez de ejecutar")
    a = p.parse_args()
    if a.freeze:
        MANIFEST.write_text(json.dumps(freeze(json.loads(a.freeze.read_bytes())), ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
        return
    if not trial.pilot.context_ok(os.environ) or os.environ.get("EARTHDATA_TOKEN"):
        raise PermissionError("trusted release push without NASA credential required")
    from archive_store import GDriveStore
    with tempfile.TemporaryDirectory() as state:
        print("RESULT", json.dumps(run(load(), GDriveStore(state_dir=state).get), ensure_ascii=False))


if __name__ == "__main__":
    main()
