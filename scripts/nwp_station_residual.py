#!/usr/bin/env python3
"""A1.3b: exact-station GLO-30 / IFS025 residual precipitation experiment.

Reuse Smith-Barstad and relieve_prevision.factors. One current explicit run;
no native-grid claim, no official ledger, no automatic calibration.
"""
from __future__ import annotations

import argparse
import json
import math
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

import nwp_station_probe as p
from fetch_dem_pirineo import tile_name, sha256 as file_sha
from relieve_prevision import factores, BARRERA_NODO_M

MODEL = "ecmwf_ifs025"
# Additional buffer to keep all five stations >20 km from DEM boundary.
DOMAIN = (42.05, 43.25, 1.05, 2.85)
STEP = 0.01
TILE_MANIFEST = "docs/datos/sepi-geo01/manifest.json"
ATTRIBUTION = "Copernicus DEM GLO-30 (DSM, EGM2008): DLR, Airbus DS, European Union/ESA; Open-Meteo/ECMWF."
PROFILE = {"wind_speed_700hPa": "m/s", "wind_direction_700hPa": "°",
           "geopotential_height_700hPa": "m", "surface_pressure": "hPa"}
TILES = [(lat, lon) for lat in (42, 43) for lon in (1, 2)]


def fetch_tiles(folder, root=p.ROOT):
    manifest = json.loads((Path(root) / TILE_MANIFEST).read_text())
    known = {x["archivo"]: x["sha256"] for x in manifest["entradas"]["glo30"]}
    files, evidence = [], []
    for lat, lon in TILES:
        name = tile_name("10", lat, lon)
        path = folder / (name + ".tif")
        url = f"https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif"
        if not path.exists():
            part = path.with_suffix(".part")
            with urllib.request.urlopen(url, timeout=120) as r, part.open("xb") as out:
                size = 0
                while chunk := r.read(1 << 20):
                    size += len(chunk)
                    if size > 200_000_000:
                        raise ValueError("oversized DEM tile")
                    out.write(chunk)
            if file_sha(part) != known.get(path.name):
                raise ValueError("DEM version mismatch")
            part.rename(path)
        h = file_sha(path)
        if h != known.get(path.name):
            raise ValueError("DEM version mismatch")
        files.append(path)
        evidence.append({"file": path.name, "sha256": h, "url": url})
    return files, evidence


def read_dem(files):
    import numpy as np
    import rasterio
    from rasterio.merge import merge
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, Resampling
    from contextlib import ExitStack
    south, north, west, east = DOMAIN
    lats = np.round(np.arange(south, north + STEP/2, STEP), 4)
    lons = np.round(np.arange(west, east + STEP/2, STEP), 4)
    h = STEP/2
    with ExitStack() as stack:
        sources = [stack.enter_context(rasterio.open(f)) for f in files]
        if any(s.crs.to_epsg() != 4326 for s in sources):
            raise ValueError("unexpected DEM CRS")
        arr, trans = merge(sources, bounds=(west-h, south-h, east+h, north+h), nodata=-32767)
    out = np.full((len(lats), len(lons)), np.nan, dtype="float64")
    reproject(arr[0], out, src_transform=trans, src_crs="EPSG:4326", src_nodata=-32767,
              dst_transform=from_origin(west-h, north+h, STEP, STEP), dst_crs="EPSG:4326",
              dst_nodata=np.nan, resampling=Resampling.average)
    if not np.isfinite(out).all():
        raise ValueError("DEM has nodata; no fill permitted")
    return lats, lons, out[::-1].copy()


def grid_nodes():
    south, north, west, east = DOMAIN
    la = [i/4 for i in range(math.floor(south*4), math.ceil(north*4)+1)]
    lo = [i/4 for i in range(math.floor(west*4), math.ceil(east*4)+1)]
    return la, lo


def parse_nodes(raw, nodes):
    data = json.loads(raw)
    if not isinstance(data, list) or len(data) != len(nodes):
        raise ValueError("incomplete model terrain")
    remaining = set(nodes)
    heights = {}
    for d in data:
        if not isinstance(d, dict) or d.get("error"):
            raise ValueError("invalid grid response")
        a, b, z = (d.get(k) for k in ("latitude", "longitude", "elevation"))
        if not all(p.finite(v) for v in (a, b, z)) or not -500 <= z <= 9000:
            raise ValueError("invalid grid elevation")
        key = (round(a*4)/4, round(b*4)/4)
        if key not in remaining or p.distance_m((a,b), key) > 1:
            raise ValueError("grid node mismatch or duplicate")
        remaining.remove(key)
        heights[key] = z
    return heights


def model_grid(run, get):
    la, lo = grid_nodes()
    nodes = [(a,b) for a in la for b in lo]
    q = {"latitude": ",".join(str(a) for a,b in nodes), "longitude": ",".join(str(b) for a,b in nodes),
         "elevation": ",".join("nan" for _ in nodes), "models": MODEL, "cell_selection": "nearest",
         "run": run.strftime("%Y-%m-%dT%H:%M"), "hourly": "temperature_2m",
         "forecast_days": 1, "timezone": "UTC"}
    url = p.ENDPOINT + "?" + urllib.parse.urlencode(q)
    raw = get(url)
    return la, lo, parse_nodes(raw, nodes), raw, url


def terrain_samples(lats, lons, z, la, lo, heights, stations):
    import numpy as np
    from build_orografia_pirineo import DIRS, U_REF, moisture, tau_f, bilinear, smith_barstad
    from build_relieve_residual import sb_con_signo, interp_malla, barrera
    grid = np.array([[heights[(a,b)] for b in lo] for a in la], float)
    residual = z - interp_malla(np.array(la), np.array(lo), grid, lats, lons)
    dx = STEP*111320*math.cos(math.radians(42.65))
    dy = STEP*111320
    samples = {}
    for s in stations:
        a, b = s["lat"], s["lon"]
        if not (lats[0] <= a <= lats[-1] and lons[0] <= b <= lons[-1]):
            raise ValueError("station outside DEM")
        samples[s["station_id"]] = {"lat": a, "lon": b, "station_alt_m": s["alt_m"],
           "dem_avg_m": bilinear(lats,lons,z,a,b), "p_oro_mmh": [], "p_oro_residual_mmh": [],
           "barrera_nodos": {}}
    for d in DIRS:
        cw, hw = moisture(d)
        full = smith_barstad(z, dx, dy, d, U_REF, cw, hw, tf=tau_f(d))
        res = sb_con_signo(residual, dx, dy, d, U_REF, cw, hw, tf=tau_f(d))
        for s in samples.values():
            a,b = s["lat"],s["lon"]
            s["p_oro_mmh"].append(round(bilinear(lats,lons,full,a,b), 4))
            s["p_oro_residual_mmh"].append(round(bilinear(lats,lons,res,a,b), 4))
    for s in samples.values():
        for key, height in heights.items():
            if p.distance_m((s["lat"],s["lon"]), key) > 30000:
                continue
            v = barrera(lats,lons,z,(s["lat"],s["lon"]),key,height)
            if v is not None:
                s["barrera_nodos"][f"{key[0]},{key[1]}"] = round(v, 2)
    return samples, {"modelo": {"U_ref_ms": U_REF}, "dem": "GLO-30 averaged at 0.01 degrees",
                     "domain": list(DOMAIN), "model": MODEL, "vertical": "EGM2008 DSM; station datum unknown"}


def corrected_rr(rr, wdir, speed, height700, ps, station_z, model_z, barrier, sample, doc):
    vals = (rr,wdir,speed,height700,ps,station_z,model_z,barrier)
    if not all(p.finite(v) for v in vals):
        return None, "UNKNOWN_INPUT"
    if rr < 0 or speed < 0 or not 0 <= wdir <= 360 or barrier < 0:
        return None, "INVALID_INPUT"
    if height700 <= max(station_z, model_z) or ps <= 700:
        return None, "BELOW_SURFACE"
    if barrier >= BARRERA_NODO_M:
        return None, "BARRIER_BLOCKED"
    f = factores(sample, doc, wdir, speed*3.6)
    if f.get("estado") != "OK" or not p.finite(f.get("C")):
        return None, "UNKNOWN_FACTOR"
    return round(rr*f["C"], 4), "EXPERIMENTAL_C"


def raw_profile_url(s, run):
    parts = urllib.parse.urlsplit(p.url_for(MODEL,s,run,p.VARIANTS[0]))
    q = dict(urllib.parse.parse_qsl(parts.query))
    q["hourly"] += "," + ",".join(PROFILE)
    q["wind_speed_unit"] = "ms"
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(q)))


def profile_by_time(raw):
    d = json.loads(raw)
    h, units = d["hourly"], d["hourly_units"]
    for k,u in PROFILE.items():
        if units.get(k) != u or not isinstance(h.get(k), list) or len(h[k]) != len(h["time"]):
            raise ValueError("profile unavailable or unit mismatch")
    # parse_response validates the same labels and UTC; no alternate time series.
    return {t: tuple(h[k][i] for k in PROFILE) for i,t in enumerate(h["time"])}


def experiment(folder, root=p.ROOT, get=p.get_bytes, now=p.clock, retain=False):
    from collections import Counter
    root = Path(root)
    stations = p.select_stations(root)
    report = {"kind": "A1_EXPERIMENTAL_RESIDUAL_PROBE", "schema": 1, "as_of": p.iso(now()),
              "model": MODEL, "g1": "PENDING", "g2": "PENDING", "ledger_records": 0,
              "campaign_started": False, "attribution": ATTRIBUTION, "stations": {},
              "catalog_sha256": p.sha256((root/p.CATALOG).read_bytes()),
              "private_originals_retained": retain}
    def save(name, raw):
        if retain:
            with (folder/name).open("xb") as out:
                out.write(raw)
    def save_json(name, data):
        save(name,(json.dumps(data,sort_keys=True,allow_nan=False)+"\n").encode())
    metadata = get(p.META_DET_URL.format(p.COMPONENTES_DET[MODEL][0]))
    acquired = now()
    run, avail = p.run_from_metadata(metadata, acquired)
    report.update(run_requested_at=p.iso(run), run_provenance="EXPLICIT_SINGLE_RUN_REQUEST_NOT_PROVIDER_ATTESTED",
                  metadata_sha256=p.sha256(metadata), provider_available_at=p.iso(avail) if avail else None)
    save("metadata.json",metadata)
    files, report["dem_tiles"] = fetch_tiles(folder, root)
    lats,lons,z = read_dem(files)
    la,lo,heights,raw_grid,grid_url = model_grid(run,get)
    report["grid"] = {"count":len(heights),"sha256":p.sha256(raw_grid),"url":grid_url,
                      "acquired_at":p.iso(now()),"provenance":"PROVIDER_REPORTED_NOT_NATIVE"}
    save("grid.json",raw_grid)
    samples, doc = terrain_samples(lats,lons,z,la,lo,heights,stations)
    tables = {"samples":samples,"config":doc,"grid_sha256":report["grid"]["sha256"],"dem_tiles":report["dem_tiles"]}
    table_bytes = (json.dumps(tables,sort_keys=True,allow_nan=False)+"\n").encode()
    report["table_sha256"] = p.sha256(table_bytes)
    save("terrain-tables.json",table_bytes)
    for s in stations:
        sid = s["station_id"]
        row = {"status":"UNKNOWN","correction_counts":{},"sample":samples[sid]}
        report["stations"][sid] = row
        try:
            u0,u1 = raw_profile_url(s,run),p.url_for(MODEL,s,run,p.VARIANTS[1])
            r0 = get(u0); t0 = now()
            r1 = get(u1); t1 = now()
            a = p.parse_response(r0,s,run,p.VARIANTS[0])
            b = p.parse_response(r1,s,run,p.VARIANTS[1])
            cut = now()
            if not acquired <= t0 <= t1 <= cut:
                raise ValueError("clock chronology")
            summary, records = p.pair_summary(a,b,cut,s)
            row.update(summary, raw_sha256=p.sha256(r0), downscaled_sha256=p.sha256(r1),
                       raw_url=u0, downscaled_url=u1, raw_acquired_at=p.iso(t0),
                       downscaled_acquired_at=p.iso(t1), cutoff_at=p.iso(cut))
            loc=a["returned_location"]; key=(round(loc[0]*4)/4,round(loc[1]*4)/4)
            if key not in heights or p.distance_m(loc,key)>1 or abs(heights[key]-loc[2])>1:
                raise ValueError("station grid inconsistent with residual grid")
            flow=profile_by_time(r0)
            bar=samples[sid]["barrera_nodos"].get(f"{key[0]},{key[1]}")
            counts=Counter()
            for rec in records:
                if rec["variable"]!="precipitation_mm":
                    continue
                label=rec["valid_to"][:16]  # wind at ending label; hourly proxy, not mean wind.
                v=flow.get(label,(None,)*4)
                speed, direction, h700, ps=v
                rr,status=corrected_rr(rec["raw_provider"],direction,speed,h700,ps,s["alt_m"],loc[2],bar,samples[sid],doc)
                rec.update(system_experimental_c=rr, correction_status=status)
                counts[status]+=1
            row.update(correction_counts=dict(counts), barrier_m=bar,
                       status="CAPTURED_EXPERIMENTAL" if counts.get("EXPERIMENTAL_C",0) else "NO_CORRECTED_WINDOWS")
            save(sid+"-raw.json",r0);save(sid+"-downscaled.json",r1);save_json(sid+"-variants.json",records)
        except Exception as exc:
            row["error_type"]=type(exc).__name__
    report["temperature_system"]="UNKNOWN_NO_VALIDATED_PROFILE_CORRECTION"
    save_json("receipt.json",report)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-dir",type=Path)
    args=parser.parse_args()
    if args.private_dir:
        folder=args.private_dir.resolve()
        if folder.is_relative_to(p.ROOT.resolve()):
            raise ValueError("private output must be outside repository")
        folder.mkdir(mode=0o700,parents=False,exist_ok=False)
        r=experiment(folder,retain=True)
    else:
        with tempfile.TemporaryDirectory(prefix="a1-terrain-") as tmp:
            r=experiment(Path(tmp))
    print(json.dumps(r,sort_keys=True,indent=2,allow_nan=False))
    return 0 if any(x["status"]=="CAPTURED_EXPERIMENTAL" for x in r["stations"].values()) else 2


if __name__=="__main__":
    raise SystemExit(main())
