"""SnowPappus sobre tres relieves reales del Pirineo con viento artificial, frente al reparto propio. Experimental.

Protocolo y límites: docs/NIVO-SNOWPAPPUS-RELIEVE.md, escrito antes de ejecutar. `terreno` necesita rasterio y la tesela
Copernicus GLO-30 N42 E001; `correr` necesita SURFEX compilado con MPI fuera del repositorio.
"""
import argparse
import hashlib
import json
import math
import re
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from geo05_microclima import factor_viento  # noqa: E402
from nivo_extended_shadow import drift_step  # noqa: E402
from nivo_snowpappus_malla import SUBLIMATION, namelist  # noqa: E402
from nivo_surfex_cdp import SOURCE_SHA256, series  # noqa: E402

# Congelado antes de ver resultados.
ZONES, WINDS = ("masella", "envalira", "arcalis"), {"N": 0., "NW": 315., "W": 270.}
SIDE, CELL, MARGIN = 20, 250., 3
HOURS, FALL, SPEED, STEP = 42, 30, 12., 300  # horas, horas de nevada, m/s a 10 m, s
BALANCE_CELL_MM, BALANCE_PERCENT, SAME_FLUX_MM = .5, .1, 1.
MIN_CHANGE_MM, RANK, SIGN, CASES_OK, RANK_BAD, SIGN_BAD = 1., .5, .75, 7, .3, .6
FIELDS = ("WSN_T_ISBA", "QT_TOT_ISBA", "LES_ISBA")
RAYS, SECTORS = range(125, 1001, 125), range(0, 360, 45)


def terrain(tile):
    """Cota media de cada celda y abrigo (Sx) por sector, con la definición de regional_grid_wind.patches."""
    import numpy as np
    import rasterio
    from rasterio.warp import Resampling, reproject, transform
    points = json.loads((ROOT/"src/pirineo_orografia.json").read_text())["puntos"]
    out = {"tile_sha256": hashlib.sha256(tile.read_bytes()).hexdigest(), "zones": {}, "crs": "EPSG:2154", "cell_m": CELL,
           "attribution": "© DLR e.V. 2010-2014 y © Airbus Defence and Space GmbH 2014-2018, Copernicus DEM GLO-30, proporcionado por la UE y la ESA"}
    with rasterio.open(tile) as src:
        for zone in ZONES:
            (x,), (y,) = transform("EPSG:4326", "EPSG:2154", [points[zone]["lon"]], [points[zone]["lat"]])
            west, south = (math.floor(v/CELL)*CELL-SIDE/2*CELL for v in (x, y))
            pad, fine = 1500, 25
            n = int((SIDE*CELL+2*pad)/fine)
            grid = np.full((n, n), np.nan, "float32")
            reproject(rasterio.band(src, 1), grid, dst_crs="EPSG:2154", resampling=Resampling.bilinear, dst_nodata=np.nan,
                      dst_transform=rasterio.transform.from_origin(west-pad, south+SIDE*CELL+pad, fine, fine))
            if np.isnan(grid).any():
                raise ValueError(f"{zone}: incomplete terrain")

            def height(px, py):
                return float(grid[int((south+SIDE*CELL+pad-py)//fine), int((px-west+pad)//fine)])
            centres = [(west+(i+.5)*CELL, south+(j+.5)*CELL) for j in range(SIDE) for i in range(SIDE)]
            half = int(CELL/2/fine)
            z, sx = [], []
            for px, py in centres:
                r, c = int((south+SIDE*CELL+pad-py)//fine), int((px-west+pad)//fine)
                z.append(round(float(grid[r-half:r+half, c-half:c+half].mean()), 1))
                here = height(px, py)
                sx.append([round(max(math.degrees(math.atan2(height(px+d*math.sin(math.radians(a)), py+d*math.cos(math.radians(a)))-here, d))
                                     for d in RAYS), 2) for a in SECTORS])
            lon, lat = transform("EPSG:2154", "EPSG:4326", [p[0] for p in centres], [p[1] for p in centres])
            out["zones"][zone] = {"west": west, "south": south, "lat": [round(v, 6) for v in lat], "lon": [round(v, 6) for v in lon], "z_m": z, "sx_deg": sx}
    return out


def edge(k, width):
    j, i = divmod(k, SIDE)
    return min(i, j, SIDE-1-i, SIDE-1-j) < width


def speeds(zone, wind):
    """Viento de cada celda con el factor de abrigo del proyecto; nulo en el borde para cerrar la malla."""
    out = []
    for k, sx in enumerate(zone["sx_deg"]):
        factor, flag = factor_viento({name: sx[int(a//45)] for name, a in WINDS.items()}, WINDS[wind])
        if flag:
            raise ValueError("unknown shelter")
        out.append(0. if edge(k, 1) else SPEED*factor)
    return out


def table(values, width=15):
    return "\n".join("".join(f"{v:{width}.8f}" for v in values[i:i+50]) for i in range(0, len(values), 50))


def simulate(surfex, suffix, work, zone_name, zone, wind, mode):
    cells, here = SIDE*SIDE, work/f"{zone_name}-{wind}-{mode}"
    here.mkdir(parents=True)
    calm = {"TA": 263.15, "QA": .0018, "LW": 240., "DIR_SW": 0., "SCA_SW": 0., "RAIN": 0., "PS": 80000., "CO2": .00062, "DIR": WINDS[wind]}
    for key, value in calm.items():
        (here/f"Forc_{key}.txt").write_text((f"{value:.9f} "*cells+"\n")*HOURS)
    (here/"Forc_SNOW.txt").write_text("".join(f"{5/3600 if h < FALL else 0:.9f} "*cells+"\n" for h in range(HOURS)))
    blow = speeds(zone, wind)
    (here/"Forc_WIND.txt").write_text("".join(" ".join(f"{1. if h < FALL else v:.5f}" for v in blow)+"\n" for h in range(HOURS)))
    (here/"Params_config.txt").write_text("\n".join([str(cells), str(HOURS), "3600.", "1996", "10", "6", "0."]+[
        table(v) for v in (zone["lon"], zone["lat"], zone["z_m"], [2.]*cells, [10.]*cells)])+"\n")
    (here/"zs").write_text("".join(f"{a} {o} {h}\n" for a, o, h in zip(zone["lat"], zone["lon"], zone["z_m"])))
    for source in [*(surfex/"MY_RUN/ECOCLIMAP").glob("*.bin"), *(surfex/"MY_RUN/DATA/CROCUS").glob("*.nc")]:
        (here/source.name).symlink_to(source.resolve())
    text = namelist((surfex/"MY_RUN/NAMELIST/cdp9697/OPTIONS.nam").read_text(), True, mode)
    for old, new in ((r"&NAM_CARTESIAN[^/]*/", f"&NAM_IGN CLAMBERT='L93', XX_LLCORNER={zone['west']}, XY_LLCORNER={zone['south']}, "
                                               f"XCELLSIZE={CELL}, NCOLS={SIDE}, NROWS={SIDE} /"),
                     (r"'CARTESIAN'", "'IGN'"), (r"XUNIF_ZS +=[^\n]*", "YZS='zs', YZSFILETYPE='ASCLLV', LEXPLICIT_SLOPE=T"),
                     (r"LPRINT = T,", "LPRINT = T, LSET_FORC_ZS = T,")):
        text, n = re.subn(old, new, text)
        if n != 1:
            raise ValueError("unexpected namelist")
    # Solo las variables que se leen: si no, cada caso ocupa más de 1 GB.
    text += "&NAM_WRITE_DIAG_SURFn LSELECT = T, CSELECT = " + ", ".join(f"'{v}'" for v in FIELDS) + " /\n"
    (here/"OPTIONS.nam").write_text(text)
    for program in ("PGD", "PREP", "OFFLINE"):
        done = subprocess.run(["mpirun", "--allow-run-as-root", "--oversubscribe", "-np", "1", str(surfex/f"exe/{program}-{suffix}")],
                              cwd=here, capture_output=True, text=True, errors="replace", timeout=900)
        if done.returncode or "ENDS CORRECTLY" not in done.stdout.upper():
            raise RuntimeError(f"{here.name}: {program} failed")
    out = {}
    for key in FIELDS:
        flat = series(here/f"{key}.TXT")
        if len(flat) % cells or len(flat)//cells < (HOURS-1)*3600//STEP or any(v != v for v in flat):
            raise ValueError(f"{here.name}: incomplete {key}")
        out[key] = [flat[i:i+cells] for i in range(0, len(flat), cells)]
    return out


def edges(flux, direction):
    """Lo que sale de cada celda (kg/s) hacia sus vecinas de sotavento, a partir del transporte del modelo (kg/m/s)."""
    east, north = (round(-f(math.radians(direction)), 12) for f in (math.sin, math.cos))
    out = []
    for k, q in enumerate(flux):
        if q <= 0:
            continue
        j, i = divmod(k, SIDE)
        for part, di, dj in ((east, 1 if east > 0 else -1, 0), (north, 0, 1 if north > 0 else -1)):
            if part:
                if not (0 <= i+di < SIDE and 0 <= j+dj < SIDE):
                    raise ValueError("snow leaves the grid")
                out.append((k, (j+dj)*SIDE+i+di, q*abs(part)*CELL))
    return out


def ours(zone, wind, snow, depth):
    """Regla ilustrativa del proyecto (regional_grid_mobile_snow) con el mismo viento general y la misma nieve, toda móvil."""
    import regional_grid_mobile_snow as rule
    sites = [{"x": k % SIDE, "y": k//SIDE, "sx_deg": sx} for k, sx in enumerate(zone["sx_deg"])]
    states, pool = [(snow, 0., depth)]*len(sites), [snow]*len(sites)
    for _ in range(HOURS-FALL):
        states, pool, _, _ = rule.mobilize(states, pool, -10., SPEED, WINDS[wind], sites)
        pool = [min(s[0], p*math.exp(-1/rule.PARAMS["mobile_tau_h"])) for s, p in zip(states, pool)]
    return [s[0]-snow for s in states]


def ranks(values):
    order, out = sorted(range(len(values)), key=values.__getitem__), [0.]*len(values)
    i = 0
    while i < len(order):
        j = i
        while j+1 < len(order) and values[order[j+1]] == values[order[i]]:
            j += 1
        for k in order[i:j+1]:
            out[k] = (i+j)/2
        i = j+1
    return out


def spearman(a, b):
    if len(set(a)) < 2 or len(set(b)) < 2:
        return None
    return statistics.correlation(ranks(a), ranks(b))


def evaluate(moving, still, zone, wind):
    water, calm, flux = moving["WSN_T_ISBA"], still["WSN_T_ISBA"], moving["QT_TOT_ISBA"]
    cells = SIDE*SIDE
    change = [water[-1][k]-water[0][k]-calm[-1][k]+calm[0][k] for k in range(cells)]
    dry = [-(sum(r[k] for r in moving["LES_ISBA"][1:])-sum(r[k] for r in still["LES_ISBA"][1:]))*STEP/SUBLIMATION for k in range(cells)]
    gain, mass, area, given = [0.]*cells, dict(enumerate(calm[-1])), dict.fromkeys(range(cells), CELL*CELL), 0.
    for row in flux[1:]:
        path = edges(row, WINDS[wind])
        for a, b, rate in path:
            gain[a] -= rate*STEP/CELL**2
            gain[b] += rate*STEP/CELL**2
            given += rate*STEP/CELL**2
        mass = drift_step(mass, area, path, STEP)["swe_kg_m2"]
    if given <= 0:
        raise ValueError("no snow moved")
    inside = [k for k in range(cells) if not edge(k, MARGIN)]
    mine = ours(zone, wind, statistics.fmean(calm[-1]), statistics.fmean(calm[-1])/150)
    a, b = [change[k] for k in inside], [mine[k] for k in inside]
    both = [(x, y) for x, y in zip(a, b) if abs(x) >= MIN_CHANGE_MM and abs(y) >= MIN_CHANGE_MM]
    rho = spearman(a, b)
    return {"moved_mm": round(given, 1), "unexplained_percent": round(100*abs(sum(change)-sum(dry))/given, 4),
            "max_unexplained_cell_mm": round(max(abs(c-g-d) for c, g, d in zip(change, gain, dry)), 4),
            "max_same_flux_difference_mm": round(max(abs(mass[k]-calm[-1][k]-change[k]) for k in range(cells)), 4),
            "rank_correlation": None if rho is None else round(rho, 3), "cells": len(inside), "cells_both_change": len(both),
            "sign_agreement": round(sum(x*y > 0 for x, y in both)/len(both), 3) if both else None,
            "eroded_mm": [round(-sum(v for v in s if v < 0), 1) for s in (a, b)],
            "change_mm": {"snowpappus": [round(v, 1) for v in change], "ours": [round(v, 1) for v in mine]}}


def verdict(rows):
    """Mecánica y patrón por separado. Un caso sin dato no cuenta como acuerdo."""
    closed = all(r["max_unexplained_cell_mm"] <= BALANCE_CELL_MM and r["unexplained_percent"] <= BALANCE_PERCENT for r in rows)
    same = all(r["max_same_flux_difference_mm"] <= SAME_FLUX_MM for r in rows)
    if any(r["rank_correlation"] is None or r["sign_agreement"] is None for r in rows):
        pattern = "UNKNOWN"
    elif sum(r["rank_correlation"] >= RANK and r["sign_agreement"] >= SIGN for r in rows) >= CASES_OK:
        pattern = "COMPATIBLE"
    elif statistics.median(r["rank_correlation"] for r in rows) < RANK_BAD or statistics.median(r["sign_agreement"] for r in rows) < SIGN_BAD:
        pattern = "INCOMPATIBLE"
    else:
        pattern = "PARTIAL"
    return {"mass_balance": "PASS" if closed else "FAIL", "same_flux": "PASS" if same else "FAIL", "pattern": pattern}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("order", choices=("terreno", "correr"))
    p.add_argument("--tile", type=Path)
    p.add_argument("--terrain", type=Path, required=True)
    p.add_argument("--surfex", type=Path)
    p.add_argument("--suffix")
    p.add_argument("--work", type=Path)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if a.order == "terreno":
        a.terrain.write_text(json.dumps(terrain(a.tile), ensure_ascii=False)+"\n", encoding="utf-8")
        return
    raw = a.terrain.read_bytes()
    zones = json.loads(raw)["zones"]
    jobs = [(z, w, m) for z in ZONES for w in WINDS for m in ("DIV", "NON")]
    with ThreadPoolExecutor(3) as pool:
        runs = dict(zip(jobs, pool.map(lambda j: simulate(a.surfex, a.suffix, a.work, j[0], zones[j[0]], j[1], j[2]), jobs)))
    rows = [{"zone": z, "wind": w, **evaluate(runs[z, w, "DIV"], runs[z, w, "NON"], zones[z], w)} for z in ZONES for w in WINDS]
    doc = {"schema": "nivo-snowpappus-relieve/1", "source_sha256": SOURCE_SHA256, "terrain_sha256": hashlib.sha256(raw).hexdigest(),
           "validated": False, "artificial_weather": True, "verdict": verdict(rows), "cases": rows,
           "attribution": "SURFEX/SnowPappus v1.0, DOI 10.5281/zenodo.7687821, CC BY 4.0 (código CeCILL-C); relieve Copernicus DEM GLO-30"}
    a.out.write_text(json.dumps(doc, ensure_ascii=False)+"\n", encoding="utf-8")
    print(doc["verdict"])
    for r in rows:
        print({k: v for k, v in r.items() if k != "change_mm"})


if __name__ == "__main__":
    main()
