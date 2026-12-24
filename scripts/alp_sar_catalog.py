"""ALP-SAR catalog-only acquisition planner. No image download or authentication."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from urllib.parse import urlparse
import requests

URL = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
# Regional candidate AOIs; full AOI coverage must be verified before processing.
AOIS = {
    "cerdanya": (1.78, 42.24, 2.15, 42.55),
    "andorra": (1.40, 42.40, 1.80, 42.68),
}

def query(aoi, start, stop):
    west, south, east, north = aoi
    ring = f"{west} {south},{east} {south},{east} {north},{west} {north},{west} {south}"
    return {
        "$filter": (
            "Collection/Name eq 'SENTINEL-1' and contains(Name,'IW_GRDH_1SDV') and "
            "not contains(Name,'_COG') and "
            f"OData.CSC.Intersects(area=geography'SRID=4326;POLYGON(({ring}))') and "
            f"ContentDate/Start ge {start}T00:00:00.000Z and "
            f"ContentDate/Start lt {stop}T00:00:00.000Z"
        ),
        "$expand": "Attributes",
        "$orderby": "ContentDate/Start asc",
        "$top": 100,
    }

def groups(products):
    out = defaultdict(list)
    rejected = []
    for p in products:
        name = p["Name"]
        attrs = {a["Name"]: a.get("Value") for a in p.get("Attributes", [])}
        orbit = attrs.get("relativeOrbitNumber")
        direction = attrs.get("orbitDirection")
        slice_no = attrs.get("sliceNumber")
        if orbit is None or direction is None or slice_no is None:
            rejected.append({"id": p["Id"], "name": name, "reason": "missing_geometry_metadata"})
            continue
        key = (name.split("_")[0], str(orbit), str(direction).upper(), str(slice_no))
        out[key].append({"id": p["Id"], "name": name, "utc": p["ContentDate"]["Start"],
                         "online": p.get("Online"), "footprint": p.get("GeoFootprint"),
                         "snow_state": "UNKNOWN"})
    return [{"geometry": list(k), "products": v, "candidate_count": len(v)}
            for k, v in sorted(out.items())], rejected

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--start", default="2026-10-01")
    parser.add_argument("--stop", default="2026-12-22")
    args = parser.parse_args()
    start, stop = [datetime.strptime(s, "%Y-%m-%d").date() for s in (args.start, args.stop)]
    if not start < stop or (stop-start).days > 120:
        raise ValueError("use a positive window of at most 120 days")
    args.out.mkdir(parents=True, exist_ok=False)
    manifest = {}
    session = requests.Session()
    for name, aoi in AOIS.items():
        url, params = URL, query(aoi, start.isoformat(), stop.isoformat())
        products = {}
        page_count = 0
        while url:
            if urlparse(url).scheme != "https" or urlparse(url).hostname != "catalogue.dataspace.copernicus.eu":
                raise ValueError("unexpected nextLink host")
            page_count += 1
            if page_count > 100:
                raise RuntimeError("pagination limit: no complete receipt")
            r = session.get(url, params=params, timeout=(15, 90))
            r.raise_for_status()
            raw = r.content
            (args.out / f"{name}_page_{page_count:03}.json").write_bytes(raw)
            page = r.json()
            for item in page["value"]:
                products[item["Id"]] = item
            url = page.get("@odata.nextLink")
            params = None
        g, rejected = groups(products.values())
        manifest[name] = {"aoi": aoi, "pages": page_count, "products": len(products),
                          "groups": g, "rejected": rejected}
    receipt = {"schema": "alp-sar-catalog-candidate-v1",
               "created_utc": datetime.now(timezone.utc).isoformat(),
               "start": args.start, "stop_exclusive": args.stop, "regions": manifest,
               "full_aoi_coverage_verified": False, "snow_state_verified": False,
               "operational": False, "ledger_eligible": False}
    (args.out / "catalog_receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False))
    files = sorted(args.out.glob("*.json"))
    (args.out / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files))
    print("ALP_SAR_CATALOG_COMPLETE", args.out)

if __name__ == "__main__":
    main()
