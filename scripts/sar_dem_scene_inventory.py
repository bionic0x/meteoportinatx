"""Plan and optionally acquire DEM tiles for the full Portinatx event scene.
Missing tiles are unresolved, never silently filled with water.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import requests

CAT_SHA = "7ca227fd0ce1469e070502cbbed14889f7daa68fa6b76b0db47eafafac1ef914"
SCENE_ID = "7eb36193-785a-4226-a173-7ca058e7eea1"
MARGIN = 0.25
BUCKETS = {30: "https://copernicus-dem-30m.s3.amazonaws.com",
           90: "https://copernicus-dem-90m.s3.amazonaws.com"}


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def tile_name(lat, lon, resolution):
    ns = "N" if lat >= 0 else "S"
    ew = "E" if lon >= 0 else "W"
    return f"Copernicus_DSM_COG_{resolution}_{ns}{abs(lat):02d}_00_{ew}{abs(lon):03d}_00_DEM"


def plan(catalog):
    if sha(catalog) != CAT_SHA:
        raise ValueError("Original scene catalog hash mismatch")
    rows = json.loads(Path(catalog).read_text())["value"]
    rows = [r for r in rows if r["Id"] == SCENE_ID]
    if len(rows) != 1 or rows[0]["GeoFootprint"]["type"] != "Polygon":
        raise ValueError("Frozen scene identity or geometry mismatch")
    ring = rows[0]["GeoFootprint"]["coordinates"][0]
    w, s = min(x[0] for x in ring), min(x[1] for x in ring)
    e, n = max(x[0] for x in ring), max(x[1] for x in ring)
    bounds = [w-MARGIN, s-MARGIN, e+MARGIN, n+MARGIN]
    tiles = [(lat, lon, "PORTINATX") for lat in range(math.floor(bounds[1]),math.ceil(bounds[3]))
             for lon in range(math.floor(bounds[0]), math.ceil(bounds[2]))]
    tiles.append((42,2,"ALP_CERDANYA"))
    return bounds, tiles


def inventory(session, out, resolution):
    r = session.get(BUCKETS[resolution]+"/tileList.txt",timeout=(15,120))
    r.raise_for_status()
    path = out / f"GLO{resolution}_tileList.txt"
    path.write_bytes(r.content)
    names = set(re.findall(r"Copernicus_DSM_COG_\d+_[NS]\d{2}_00_[EW]\d{3}_00_DEM",r.text))
    if len(names) < 1000:
        raise ValueError("Unexpected provider tile inventory")
    return names, sha(path)


def acquire(session, url, dest):
    part = dest.with_suffix(".tif.part")
    if part.exists() or dest.exists():
        raise FileExistsError(dest)
    with session.get(url,stream=True,timeout=(20,180)) as response:
        response.raise_for_status()
        with part.open("xb") as f:
            for chunk in response.iter_content(1024*1024):
                if chunk:
                    f.write(chunk)
        size = response.headers.get("Content-Length")
        if size is not None and int(size) != part.stat().st_size:
            raise ValueError("Incomplete HTTP payload")
    import rasterio
    import numpy as np
    with rasterio.open(part) as d:
        if d.shape != (3600,3600) or d.count != 1 or d.crs.to_epsg()!=4326:
            raise ValueError("Unexpected native tile grid")
        if not np.all(np.isfinite(d.read(1,masked=True).compressed())):
            raise ValueError("Nonfinite DEM data")
        bounds = list(d.bounds)
    part.rename(dest)
    return dict(bytes=dest.stat().st_size,sha256=sha(dest),bounds=bounds)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--download",action="store_true")
    args = parser.parse_args()
    bounds, tiles = plan(args.catalog)
    args.out.mkdir(parents=True,exist_ok=False)
    with requests.Session() as session:
        g30,h30 = inventory(session,args.out,30)
        g90,h90 = inventory(session,args.out,90)
        rows = []
        for lat,lon,domain in tiles:
            a,b = tile_name(lat,lon,10),tile_name(lat,lon,30)
            present = a in g30
            status = "GLO30_LISTED" if present else ("GLO90_ONLY" if b in g90 else "ABSENT_BOTH_UNRESOLVED")
            row = dict(domain=domain,lat=lat,lon=lon,glo30=a,glo90=b,status=status)
            if args.download and present:
                name = a+".tif"
                row.update(acquire(session,BUCKETS[30]+"/"+a+"/"+name,args.out/name))
                row["file"] = name
            rows.append(row)
            print(domain,a,status,flush=True)
    receipt = dict(schema="sar-dem-scene-inventory-v1",created_utc=datetime.now(timezone.utc).isoformat(),
                   source_catalog_sha256=CAT_SHA,scene_id=SCENE_ID,margin_degrees=MARGIN,
                   candidate_bounds=bounds,inventory_sha256={"GLO30":h30,"GLO90":h90},tiles=rows,
                   download_requested=args.download,water_coverage_verified=False,
                   full_scene_coverage_verified=False,operational=False,ledger_eligible=False)
    (args.out/"inventory_receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False))
    files = sorted(p for p in args.out.iterdir() if p.is_file())
    (args.out/"SHA256SUMS").write_text("".join(f"{sha(p)}  {p.name}\n" for p in files))
    print("SAR_DEM_INVENTORY_COMPLETE")

if __name__=="__main__":
    main()
