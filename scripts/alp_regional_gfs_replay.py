#!/usr/bin/env python3
"""Compare frozen regional and GFS profiles at one common decision cutoff."""
import argparse
from collections import Counter
from datetime import timedelta
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import statistics
import zipfile

from alp_regional_paired_replay import (
    BANDS, MAX_BYTES, MAX_GAP, MODELS, PIN, band_values, finite,
    load_response, utc, window_state,
)

GFS = "ncep_gfs_seamless"
MANIFEST = "4cf014810dd45d1068c072a03a2af63c055803d03f69ab3c003b9bf6a2faad4a"
OBJECT = "e9f6fbe4d5102ce545d9e332ca98af6285efb6e0e40432db24bf24adc897e7b0"
REL = "perfiles/ncep_gfs_seamless/2026/12/18/0600Z.json.gz"
SITES = {"masella": (42.35, 1.9), "la_molina": (42.3361, 1.9405),
         "font_romeu": (42.5047, 2.0392)}


def checked(raw, expected, size):
    if len(raw) != size or sha256(raw).hexdigest() != expected:
        raise ValueError("frozen input mismatch")
    return raw


def gfs_record(manifest_raw, object_raw):
    m = json.loads(checked(manifest_raw, MANIFEST, 11008))
    if (m["schema"] != "alp-operate/1" or not m["remote_readback_verified"]
            or m["refresh"]["nwp_objects"][REL] != OBJECT
            or m["refresh"]["capture_selection"]["selected"] != "20261218T121628Z"):
        raise ValueError("manifest lineage mismatch")
    with gzip.GzipFile(fileobj=io.BytesIO(checked(object_raw, OBJECT, 120156))) as gz:
        raw = gz.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("oversized decoded record")
    g = json.loads(raw)
    t = g["tiempos"]
    if (g["pista"] != "perfiles" or g["modelo"] != GFS
            or t["inicializacion_estado"] != "OK"
            or t["inicializacion_utc"] != "2026-12-18T06:00:00+00:00"
            or t["descarga_utc"] != "2026-12-18T12:21:07+00:00"):
        raise ValueError("GFS identity or acquisition mismatch")
    if len(g["puntos"]) != len(g["original"]["json"]):
        raise ValueError("point/response mapping mismatch")
    return g


def gfs_site(g, site):
    matches = [(p, row) for p, row in zip(g["puntos"], g["original"]["json"], strict=True)
               if p["id"] == site]
    if len(matches) != 1:
        raise ValueError("missing or duplicate site")
    p, row = matches[0]
    if ((p["lat_pedida"], p["lon_pedida"]) != SITES[site]
            or p["cota_pedida_m"] != "nan" or row["utc_offset_seconds"] != 0
            or (p["lat_proveedor"], p["lon_proveedor"], p["cota_proveedor_m"]) !=
               (row["latitude"], row["longitude"], row["elevation"])):
        raise ValueError("point identity mismatch")
    times = [utc(t) for t in row["hourly"]["time"]]
    if times != sorted(set(times)) or any(t.minute or t.second or t.microsecond for t in times):
        raise ValueError("invalid GFS time labels")
    return row, {t: i for i, t in enumerate(times)}, utc(g["tiempos"]["descarga_utc"])


def counts(times, values):
    """Three rows of time-by-altitude samples; overlap is not independence."""
    if len(values) != 3 or any(len(v) != len(times) for v in values):
        raise ValueError("sample dimensions")
    if any(len(row) != len(BANDS) for series in values for row in series):
        raise ValueError("band dimensions")
    if times != sorted(set(times)) or any(b-a != timedelta(hours=1) for a,b in zip(times,times[1:])):
        raise ValueError("non-contiguous common axis")
    hourly = Counter()
    windows = {str(th): Counter() for th in (-2, -4)}
    differences = [[], []]
    symbols = {"cold": "C", "not_cold": "W", "unknown": "?"}
    for i in range(len(times)):
        for j in range(len(BANDS)):
            x = [v[i][j] for v in values]
            hourly["".join("1" if finite(v) else "0" for v in x)] += 1
            if all(finite(v) for v in x):
                for k in range(2):
                    differences[k].append(x[k]-x[2])
    for i in range(max(0,len(times)-3)):
        for j in range(len(BANDS)):
            for th in (-2,-4):
                code = "".join(symbols[window_state([v[k][j] for k in range(i,i+4)],th)] for v in values)
                windows[str(th)][code] += 1
    return hourly, windows, differences


def audit(regional, manifest_raw, object_raw):
    if regional.stat().st_size != 42586 or sha256(regional.read_bytes()).hexdigest() != PIN:
        raise ValueError("regional ZIP mismatch")
    g = gfs_record(manifest_raw, object_raw)
    total = Counter()
    total_windows = {str(th): Counter() for th in (-2,-4)}
    diffs = [[], []]
    sites = {}
    with zipfile.ZipFile(regional) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_BYTES or z.testzip() is not None:
            raise ValueError("invalid archive")
        rec = json.loads(z.read("receipt.json"))
        for model in MODELS:
            m = rec["models"][model]
            if (m["status"], m["cycle_requested"], m["cycle_after"]) != (
                    "CAPTURED_UNATTESTED", "2026-12-18T09:00:00+00:00", "2026-12-18T09:00:00+00:00"):
                raise ValueError("regional requested cycle mismatch")
        for site in SITES:
            rows = [load_response(z, rec, m, site) for m in MODELS] + [gfs_site(g,site)]
            cutoff = max(d[2] for d in rows)
            times = sorted(t for t in set.intersection(*(set(d[1]) for d in rows)) if t > cutoff)
            if len(times) != 67:
                raise ValueError("frozen common horizon mismatch")
            values = [[band_values(d[0],m,d[1][t]) for t in times]
                      for m,d in zip((*MODELS,GFS),rows,strict=True)]
            h,w,diff = counts(times,values)
            total.update(h)
            for th in w:
                total_windows[th].update(w[th])
            for i in range(2):
                diffs[i].extend(diff[i])
            sites[site] = {"cutoff_utc": cutoff.isoformat(),
                           "common_first_utc": times[0].isoformat(), "common_last_utc": times[-1].isoformat(),
                           "coverage": dict(h), "four_sample_starts": {th:dict(c) for th,c in w.items()},
                           "returned_grid": {m: {k: row[0][k] for k in ("latitude","longitude","elevation")}
                                             for m,row in zip((*MODELS,GFS),rows,strict=True)}}
    return {"schema": "alp-regional-gfs-replay/1", "model_order": [*MODELS,GFS],
            "source_sha256": {"regional_zip": PIN,"alp_manifest": MANIFEST,"gfs_record": OBJECT},
            "cycle_utc": {MODELS[0]:"2026-12-18T09:00:00Z",MODELS[1]:"2026-12-18T09:00:00Z",GFS:"2026-12-18T06:00:00Z"},
            "same_cycle": False, "regional_cycle_attested": False, "max_vertical_gap_m": MAX_GAP,
            "sites": sites, "coverage": dict(total),
            "four_sample_starts": {th:dict(c) for th,c in total_windows.items()},
            "differences_vs_gfs_on_all_three_valid": {m: {"n": len(d), "mean_c":statistics.mean(d) if d else None,
                            "mean_absolute_c":statistics.mean(abs(v) for v in d) if d else None}
                            for m,d in zip(MODELS,diffs,strict=True)},
            "scope": "different cycles, common post-acquisition valid times, model disagreement not error against observations",
            "scientific_skill_verified": False, "operational_release_ready": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--regional",type=Path,required=True)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--gfs",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=audit(a.regional,a.manifest.read_bytes(),a.gfs.read_bytes())
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:result[k] for k in ("coverage","four_sample_starts","differences_vs_gfs_on_all_three_valid")},allow_nan=False))


if __name__ == "__main__":
    main()
