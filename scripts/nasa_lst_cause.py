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
from pathlib import Path
from statistics import fmean, median, stdev

import build_lst_terrain as terrain
import nasa_lst_review as review
import nasa_lst_trial as trial
import nasa_surface_decode as dec
import provider_public_native as public

MANIFEST = trial.pilot.ROOT / "docs/datos/geo-obs/nasa-lst-cause-20261225.json"
PROTOCOL = {
    "passes": "cielo claro en Z3, Z9 y ZC; aire mediano de 4 °C o más y al menos 3 estaciones con 300 mm o más, desde 2000 m",
    "pixels": "limpios o dudosos con temperatura, entre 2000 y 2400 m de altitud media en su ventana de unos 850 m",
    "bands_m": [2000, 2100, 2200, 2300, 2400], "treeless_pct": 5, "forest_pct": 25, "min_pixels": 10, "min_passes": 6,
    "contrasts": {
        "FOREST": "con bosque menos sin bosque, a igual franja de 100 m, orientación norte o sur y marca",
        "ALTITUDE": "sin bosque: 2000-2200 m menos 2200-2400 m, a igual orientación y marca",
        "FLAG": "dudosos menos limpios, a igual franja, orientación y bosque"},
    "estimate": "diferencia de medianas en cada celda de comparación, media por pasada, intervalo t al 90 % entre pasadas",
    "reading": {"RELEVANT": "intervalo entero por encima de +1 °C", "SMALL": "intervalo entero dentro de ±1 °C",
                "UNDETERMINED": "cualquier otro caso o menos de 6 pasadas"},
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


def contrast(pixels, name):
    """Media, en una pasada, de las diferencias de medianas entre celdas iguales en todo menos en el factor."""
    cells = {}
    for band, sunny, cover, kind, lst in pixels:
        if name == "FOREST":
            key, side = (band, sunny, kind), {"FOREST": 1, "TREELESS": 0}[cover]
        elif name == "FLAG":
            key, side = (band, sunny, cover), {"NEAR": 1, "CLEAN": 0}[kind]
        elif cover == "TREELESS":
            key, side = (sunny, kind), int(band < 2)
        else:
            continue
        cells.setdefault(key, ([], []))[side].append(lst)
    gaps = [median(b)-median(a) for a, b in cells.values() if min(len(a), len(b)) >= PROTOCOL["min_pixels"]]
    return round(fmean(gaps), 2) if gaps else None


def reading(values):
    if not PROTOCOL["min_passes"] <= len(values) <= max(T95):
        return {"passes": len(values), "mean_c": None, "interval90_c": None, "reading": "UNDETERMINED"}
    half, mean, limit = T95[len(values)]*stdev(values)/len(values)**.5, fmean(values), PROTOCOL["relevant_c"]
    low, high = mean-half, mean+half
    return {"passes": len(values), "mean_c": round(mean, 2), "interval90_c": [round(low, 2), round(high, 2)],
            "reading": "RELEVANT" if low > limit else "SMALL" if -limit <= low and high <= limit else "UNDETERMINED"}


def analyse(by_pass):
    gaps = {name: {d: contrast(p, name) for d, p in by_pass.items()} for name in PROTOCOL["contrasts"]}
    groups = {}
    for cover in ("TREELESS", "FOREST"):
        for half, bands in (("2000-2200", (0, 1)), ("2200-2400", (2, 3))):
            for kind in ("CLEAN", "NEAR"):
                v = [x[4] for p in by_pass.values() for x in p if x[2] == cover and x[0] in bands and x[3] == kind]
                groups[f"{cover} {half} {kind}"] = {"n": len(v), "median_c": round(median(v), 1),
                                                    "above_2c_pct": round(100*sum(x > 2 for x in v)/len(v))} if v else {"n": 0}
    return {"contrasts": {n: {**reading([v for v in g.values() if v is not None]), "per_pass": g} for n, g in gaps.items()},
            "groups": groups}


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
    argparse.ArgumentParser(description=__doc__).parse_args()
    if not trial.pilot.context_ok(os.environ) or os.environ.get("EARTHDATA_TOKEN"):
        raise PermissionError("trusted release push without NASA credential required")
    from archive_store import GDriveStore
    with tempfile.TemporaryDirectory() as state:
        print("RESULT", json.dumps(run(load(), GDriveStore(state_dir=state).get), ensure_ascii=False))


if __name__ == "__main__":
    main()
