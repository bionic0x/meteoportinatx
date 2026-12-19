#!/usr/bin/env python3
"""Frozen minimal GEO-OBS S2 pilot plan; optional manual OIDC graph validation only."""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path

from geo_obs_geo05_synthetic import load_boundary

ENDPOINT = "https://openeo.dataspace.copernicus.eu/openeo/1.2"
COLLECTION = "SENTINEL2_L2A"
BANDS = ["B03", "B11", "SCL"]
INTERVAL = ["2026-12-15T00:00:00Z", "2026-12-16T00:00:00Z"]
SIDE = 200
CRS = "EPSG:32631"

def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def digest(data):
    return hashlib.sha256(canonical(data)).hexdigest()

def select_square(boundary):
    """Geometry-only selection; never search for snow or clear pixels."""
    from shapely.geometry import box
    if boundary.is_empty or not boundary.is_valid:
        raise ValueError("invalid pinned geometry")
    interior = boundary.buffer(-180)
    if interior.is_empty:
        raise ValueError("no sufficiently wide interior")
    center = interior.representative_point()
    x = math.floor(center.x / 20) * 20
    y = math.floor(center.y / 20) * 20
    west, south, east, north = x-100, y-100, x+100, y+100
    if not boundary.covers(box(west, south, east, north)):
        raise ValueError("pilot square outside pinned boundary")
    return {"west": west, "south": south, "east": east, "north": north, "crs": CRS}

def make_graph(extent):
    if (extent.get("crs") != CRS or
        extent["east"]-extent["west"] != SIDE or extent["north"]-extent["south"] != SIDE or
        not all(type(extent[k]) is int and extent[k]%20==0 for k in ("west","east","south","north"))):
        raise ValueError("invalid pilot extent")
    return {
        "load": {"process_id":"load_collection","arguments":{
            "id":COLLECTION,"spatial_extent":dict(extent),
            "temporal_extent":list(INTERVAL),"bands":list(BANDS)}},
        "save": {"process_id":"save_result","arguments":{
            "data":{"from_node":"load"},"format":"NetCDF","options":{}},"result":True}
    }

def make_plan():
    boundary, source = load_boundary("grandvalira")
    extent = select_square(boundary)
    graph = make_graph(extent)
    geometry = {"crs":CRS,"extent":extent,"selection":"inward_buffer_180m_representative_point_floor20",
                "planar_area_m2":SIDE*SIDE,"boundary_source":source}
    return {"schema":"geo-obs-openeo-s2-pilot-plan/0.1",
            "status":"PLANNED_NOT_EXECUTED","ledger_eligible":False,
            "backend_endpoint":ENDPOINT,"geometry":geometry,"geometry_sha256":digest(geometry),
            "temporal_extent":list(INTERVAL),
            "selection":"15-Dec optical diagnostic date already fixed in GEO-OBS-01; before 17-Dec SWS",
            "process_graph":graph,"process_graph_sha256":digest(graph),
            "nominal_10m_cells":400,"nominal_20m_cells":100,
            "requested_bands":list(BANDS),"processing_jobs":0,
            "budget_credits_proposed":10,"credits_consumed":None,
            "budget_enforcement_verified":False,
            "output_scope":"Backend-returned sample values only; physical units, scale/offset, native support, SCL semantics, time and nodata require audit.",
            "not_a_record_reason":"No remote result, verified actual support or QA; no v0.2 record emitted."}

def authenticate_validate(plan):
    """Local authorized session only; no create_job, start, execute or downloads."""
    import openeo
    connection=openeo.connect(ENDPOINT)
    connection.authenticate_oidc()
    connection.describe_account() # identity check; never serialize account fields
    errors=connection.validate_process_graph(plan["process_graph"])
    return {"status":"VALIDATED_NO_EXECUTION" if len(errors)==0 else "VALIDATION_REJECTED",
            "validation_error_count":len(errors),
            "client_version":getattr(openeo,"__version__",None),
            "processing_jobs":0,"credits_consumed":None,"account_balance":"NOT_RECORDED"}

def self_test():
    from shapely.geometry import box
    e=select_square(box(0,0,1000,1000))
    g=make_graph(e)
    assert e["east"]-e["west"]==200 and e["north"]-e["south"]==200
    assert g["load"]["arguments"]["temporal_extent"]==INTERVAL
    assert g["load"]["arguments"]["bands"]==BANDS
    assert set(n["process_id"] for n in g.values())=={"load_collection","save_result"}
    assert digest(g)==digest(json.loads(canonical(g)))
    for bad in (box(0,0,100,100),):
        try:
            select_square(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("undersized geometry accepted")
    p=make_plan()
    assert p["geometry"]["planar_area_m2"]==40000
    assert p["process_graph_sha256"]==digest(p["process_graph"])
    assert p["ledger_eligible"] is False and p["processing_jobs"]==0

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    parser.add_argument("--graph-out",type=Path,help="Optional standalone canonical process graph JSON for manual review/import")
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--validate",action="store_true",
                        help="Manual authenticated validation; never launches a job")
    args=parser.parse_args()
    if args.self_test:
        if args.validate or args.graph_out:
            parser.error("self-test is offline and does not write artifacts")
        self_test()
        print("Offline pilot checks passed")
        return 0
    if not args.out or args.out.exists():
        parser.error("--out must be a new file")
    if args.graph_out and (args.graph_out.exists() or args.graph_out.resolve()==args.out.resolve()):
        parser.error("--graph-out must be a separate new file")
    plan=make_plan()
    if args.graph_out:
        # Exact byte hash equals process_graph_sha256; no wrapper or trailing newline.
        with args.graph_out.open("xb") as graph_file:
            graph_file.write(canonical(plan["process_graph"]))
    plan["generated_utc"]=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
    if args.validate:
        try:
            plan["validation"]=authenticate_validate(plan)
        except Exception as e:
            plan["validation"]={"status":"AUTH_OR_VALIDATION_FAILED","error_type":type(e).__name__}
    else:
        plan["validation"]={"status":"NOT_REQUESTED"}
    plan["sha256_receipt"]=digest(plan)
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(plan,f,indent=2,allow_nan=False)
        f.write("\n")
    return 0 if not args.validate or plan["validation"]["status"]=="VALIDATED_NO_EXECUTION" else 2

if __name__=="__main__":
    raise SystemExit(main())
