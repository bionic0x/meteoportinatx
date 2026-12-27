"""ALICE-15 targeted supplement. Prior negative receipts and exact public catalogue retained."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import urlencode, unquote, urlsplit
from urllib.request import build_opener, Request

import alice_public_witness as src

TARGETS = ("wmop10", "cnig-mdt", "cnig-lidar", "acrr", "dbzh")
WMOP10 = src.WMOP + "roms_wmop_surface_20251010.nc"
WMOP10_URL = src.SOCIB + "fileServer/" + WMOP10
# Exact provider urlPath independently found in prior XML, SHA256 b45fea3c...d0c.
POINTS = ((1.5171719226530447, 39.10977337348625),
          (1.51511336996286, 39.108665899177296))


def cnig_url(target, point):
    if target not in ("cnig-mdt", "cnig-lidar") or point not in POINTS:
        raise ValueError("outside fixed point inventory")
    geom = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": list(point)}}]}
    return src.CNIG + "archivosSerie?" + urlencode({
        "numPagina": "1", "codAgr": "MOMDT",
        "codSerie": "MDT01" if target == "cnig-mdt" else "LIDA3",
        "coordenadas": json.dumps(geom, separators=(",", ":")),
        "totalArchivos": "40091" if target == "cnig-mdt" else "545128",
    })


def approved(url, target):
    if target == "wmop10":
        return url == WMOP10_URL
    if target in ("cnig-mdt", "cnig-lidar"):
        return url in {cnig_url(target, p) for p in POINTS}
    return target in ("acrr", "dbzh") and src.approved(url, target)


def get(url, target, out, cap, report, metadata=False):
    if not approved(url, target):
        raise ValueError("URL not allowed")
    headers = {"User-Agent": "MeteoPortinatx-ALICE15/0.8", "Accept-Encoding": "identity"}
    if target.startswith("cnig-"):
        headers["Referer"] = src.CNIG + ("modelo-digital-terreno-mdt50cm" if target == "cnig-mdt" else "lidar-tercera-cobertura")
        headers["X-Requested-With"] = "XMLHttpRequest"
    report["attempts"] += 1
    row = {}
    report["responses"].append(row)
    partial = out.with_suffix(out.suffix + ".part")
    try:
        with build_opener(src.NoRedirect()).open(Request(url, headers=headers), timeout=70) as res:
            row.update(status=res.status, encoding=res.headers.get("Content-Encoding","identity"))
            if res.status == 204:
                return None
            if res.status != 200:
                raise ValueError("unexpected status")
            if row["encoding"] not in (("identity","gzip") if metadata else ("identity",)):
                raise ValueError("unexpected encoding")
            declared = res.headers.get("Content-Length")
            if declared is not None and not 0 < int(declared) <= cap:
                raise ValueError("declared cap")
            size = 0
            h = hashlib.sha256()
            with partial.open("xb") as f:
                while True:
                    data = res.read(min(src.MIB, cap-size+1))
                    if not data:
                        break
                    size += len(data)
                    if size > cap:
                        raise ValueError("stream cap")
                    h.update(data)
                    f.write(data)
            if not size or (declared is not None and size != int(declared)):
                raise ValueError("body incomplete")
        info = {"name": out.name, "bytes": size, "sha256": h.hexdigest()}
        if metadata:
            raw = partial.read_bytes()
            if row["encoding"] == "gzip":
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as gz:
                    raw = gz.read(cap+1)
                if len(raw) > cap:
                    raise ValueError("decompressed cap")
            if re.search(rb"(?i)x-amz-signature|x-amz-credential|access_token|signature=", raw):
                info["withheld"] = True
                report["files"].append(info)
                return None
        else:
            raw = None
        partial.rename(out)
        report["files"].append(info)
        return raw if metadata else out
    except HTTPError as exc:
        row["status"] = exc.code
        raise
    finally:
        partial.unlink(missing_ok=True)


def candidates(raw, target):
    txt = raw.decode("utf-8", errors="replace")
    names = (r"MDT50CM-[A-Z0-9-]+-COB3-V2\.tif" if target == "cnig-mdt"
             else r"PNOA-[A-Z0-9-]+-NPC03\.laz")
    found = set()
    for row in re.findall(r"<tr\b[^>]*>.*?</tr>", txt, re.I|re.S):
        ids = set(re.findall(r"detalleArchivo\?sec=(\d+)", row))
        files = set(re.findall(names, row, re.I))
        if len(ids) == len(files) == 1:
            found.add((next(iter(ids)),next(iter(files))))
    return [{"catalogue_id": a,"filename": b,"geographic_extent_verified":False}
            for a,b in sorted(found)]


def capture(target, out, report, fetch=get):
    if target == "wmop10":
        p = fetch(WMOP10_URL,target,out/WMOP10.rsplit("/",1)[-1],256*src.MIB,report)
        if p is None or not src.nc_signature(p):
            raise ValueError("NetCDF source signature")
        report["state"]="SOURCE_CONTAINER_RECEIVED_SEMANTIC_QC_PENDING"
        return
    if target.startswith("cnig-"):
        report["point_queries"]=[]
        for i,p in enumerate(POINTS):
            raw=fetch(cnig_url(target,p),target,out/f"point{i}.response",4*src.MIB,report,True)
            report["point_queries"].append({"lon_lat":p,"candidates":candidates(raw,target) if raw else []})
        report["state"]="LOCAL_CATALOGUE_CANDIDATES_ONLY" if any(x["candidates"] for x in report["point_queries"]) else "NO_LOCAL_TILE_ID_VERIFIED"
        return
    raw=fetch(src.radar_url(target),target,out/"metadata.response",4*src.MIB,report,True)
    if raw is None:
        report["state"]="NO_DATA_204_OR_WITHHELD"
        return
    links=src.radar_links(raw,target)
    if not links:
        report["state"]="CATALOGUE_RECEIVED_NO_APPROVED_EXACT_OBJECT"
        return
    url=links[0]
    name=unquote(urlsplit(url).path).rsplit("/",1)[-1]
    p=fetch(url,target,out/name,64*src.MIB,report)
    if p is None:
        raise ValueError("no ODIM bytes")
    with p.open("rb") as f:
        if f.read(8)!=b"\x89HDF\r\n\x1a\n":
            raise ValueError("ODIM source signature")
    report["state"]="SOURCE_CONTAINER_RECEIVED_SEMANTIC_QC_PENDING"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target",choices=TARGETS,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--execute",action="store_true")
    args=parser.parse_args()
    if not args.execute:
        print("PLAN_ONLY")
        return 0
    args.out.mkdir(parents=True,exist_ok=False)
    report={"schema":"alice-public-supplement/1","target":args.target,"attempts":0,
            "responses":[],"files":[],"state":"UNKNOWN","operational":False,
            "physical_validation":False,"ledger_eligible":False}
    try:
        capture(args.target,args.out,report)
    except Exception as exc:
        report["error_type"]=type(exc).__name__
    (args.out/"receipt.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(report["state"],report["attempts"])
    return int(report["state"]!="SOURCE_CONTAINER_RECEIVED_SEMANTIC_QC_PENDING")


if __name__=="__main__":
    raise SystemExit(main())
