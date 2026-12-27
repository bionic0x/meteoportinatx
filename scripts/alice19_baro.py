"""ALICE19 bounded L1 pressure catalogue and unique native source."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit
from urllib.request import build_opener, Request
from urllib.error import HTTPError
import xml.etree.ElementTree as ET
from alice_public_witness import NoRedirect, nc_signature

HOST="https://thredds.socib.es/thredds/"
STATION="mooring/barometer/station_santantoni-scb_baro010/L1/"
ROOT=HOST+"catalog/"+STATION
MIB=1024**2
XLINK="{http://www.w3.org/1999/xlink}href"


def approved(url, kind):
    p=urlsplit(url)
    prefix=ROOT if kind=="catalog" else HOST+"fileServer/"+STATION
    return (url.startswith(prefix) and p.scheme=="https" and
            p.netloc=="thredds.socib.es" and not p.query and not p.fragment and
            "%" not in p.path and ".." not in p.path and
            url.endswith("catalog.xml" if kind=="catalog" else ".nc"))


def fetch(url, kind, dst, report):
    if not approved(url,kind) or len(report["attempts"])>=5:
        raise ValueError("outside fixed source contract")
    row={"url":url}
    report["attempts"].append(row)
    cap=(4 if kind=="catalog" else 64)*MIB
    tmp=dst.with_suffix(dst.suffix+".part")
    size=0
    sha=hashlib.sha256()
    try:
        with build_opener(NoRedirect()).open(Request(url,headers={
                "User-Agent":"MeteoPortinatx-ALICE19/0.8","Accept-Encoding":"identity"}),timeout=60) as res:
            row["http_status"]=res.status
            declared=res.headers.get("Content-Length")
            if res.status!=200 or res.headers.get("Content-Encoding","identity")!="identity":
                raise ValueError("response")
            if declared is not None and not 0<int(declared)<=cap:
                raise ValueError("declared cap")
            with tmp.open("xb") as f:
                while True:
                    data=res.read(min(MIB,cap-size+1))
                    if not data:
                        break
                    size+=len(data)
                    if size>cap:
                        raise ValueError("stream cap")
                    sha.update(data)
                    f.write(data)
            if not size or (declared is not None and size!=int(declared)):
                raise ValueError("incomplete")
        if kind=="native" and not nc_signature(tmp):
            raise ValueError("native container signature")
        tmp.rename(dst)
        row.update(file=dst.name,bytes=size,sha256=sha.hexdigest())
        return dst
    except HTTPError as exc:
        row["http_status"]=exc.code
        raise
    finally:
        tmp.unlink(missing_ok=True)


def inspect(path,url):
    root=ET.fromstring(path.read_bytes())
    folders=[]
    candidates=[]
    all_datasets=[]
    for e in root.iter():
        tag=e.tag.rsplit("}",1)[-1]
        if tag=="catalogRef":
            link=urljoin(url,e.get(XLINK,""))
            if approved(link,"catalog"):
                folders.append(link)
        if tag!="dataset" or not e.get("urlPath"):
            continue
        rel=e.get("urlPath")
        target=HOST+"fileServer/"+rel
        all_datasets.append(rel)
        if not approved(target,"native"):
            continue
        times={}
        for t in e.iter():
            if t.tag.rsplit("}",1)[-1]=="timeCoverage":
                times={v.tag.rsplit("}",1)[-1]:v.text or "" for v in t}
        event=(times.get("start","")[:10]<="2025-10-09" and
               times.get("end","")[:10]>="2025-10-15" and bool(times.get("start")))
        name=rel.rsplit("/",1)[-1]
        monthly=bool(re.search(r"(?<!\d)2025[-_]?10(?!\d)",name))
        if event or monthly:
            candidates.append({"url":target,"coverage":times,"monthly_name_only":not event})
    return sorted(set(folders)),candidates,all_datasets


def capture(out,report):
    pending=[ROOT+"catalog.xml"]
    seen=set()
    candidates={}
    while pending and len(seen)<4:
        url=pending.pop(0)
        if url in seen:
            continue
        seen.add(url)
        path=fetch(url,"catalog",out/f"catalog{len(seen)}.xml",report)
        folders,rows,all_rows=inspect(path,url)
        report["catalogues"].append({"url":url,"folders":folders,"datasets":all_rows,"candidates":rows})
        candidates.update({x["url"]:x for x in rows})
        for link in folders:
            relative=link[len(ROOT):]
            if relative in ("2025/catalog.xml","2025/10/catalog.xml","2025-10/catalog.xml"):
                pending.append(link)
    if len(candidates)!=1:
        report["state"]="NO_UNIQUE_EVENT_NATIVE_OBJECT"
        return
    url=next(iter(candidates))
    fetch(url,"native",out/url.rsplit("/",1)[-1],report)
    report["state"]="NATIVE_CONTAINER_RECEIVED_TIME_QC_PENDING"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--execute",action="store_true")
    a=p.parse_args()
    if not a.execute:
        return 0
    a.out.mkdir(parents=True,exist_ok=False)
    r={"schema":"alice19-baro/1","state":"UNKNOWN","attempts":[],"catalogues":[],
       "physical_validation":False,"operational":False,"ledger_eligible":False}
    try:
        capture(a.out,r)
    except Exception as exc:
        r["error_type"]=type(exc).__name__
    (a.out/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
    print(r["state"])
    return int(r["state"]!="NATIVE_CONTAINER_RECEIVED_TIME_QC_PENDING")


if __name__=="__main__":
    raise SystemExit(main())
