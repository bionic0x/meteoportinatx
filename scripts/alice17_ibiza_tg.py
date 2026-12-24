"""Bounded public Copernicus Marine IbizaTG discovery and native-file pilot.
No credentials, no provider internal endpoints, no redirects or broad dataset acquisition.
"""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import build_opener, Request
from alice_public_witness import NoRedirect, nc_signature

PRODUCT = "INSITU_GLO_PHY_SSH_DISCRETE_MY_013_053"
STAC = "https://stac.marine.copernicus.eu/metadata/" + PRODUCT + "/"
DATASETS = ("cmems_obs-ins_eur_phy-ssh_my_tide-surge_PT1H-m",
            "cmems_obs-ins_glo_phy-ssh_my_na_PT1H")
HOSTS = {"s3.waw3-1.cloudferro.com", "s3.waw4-1.cloudferro.com"}
MIB = 1024**2
STATION = re.compile(r"(?:^|[_/.-])IbizaTG(?:[_/.-]|$)", re.I)


def safe(url, meta=False):
    p = urlsplit(url)
    if p.scheme != "https" or p.username or p.password or p.port or p.query or p.fragment:
        raise ValueError("unsafe URL")
    if meta:
        return p.netloc == "stac.marine.copernicus.eu" and url.startswith(STAC) and ".." not in p.path
    return (p.netloc in HOSTS and re.match(r"^/mdl-native-\d+/native/"+PRODUCT+r"/",p.path)
            and ".." not in p.path and "%" not in p.path)


def get(url, path, cap, report, meta=False):
    if not safe(url,meta):
        raise ValueError("URL outside fixed product")
    if len(report["attempts"]) >= 12:
        raise ValueError("request cap")
    row={"url":url}
    report["attempts"].append(row)
    part=path.with_suffix(path.suffix+".part")
    size=0
    sha=hashlib.sha256()
    try:
        req=Request(url,headers={"Accept-Encoding":"identity","User-Agent":"MeteoPortinatx-ALICE17/0.8"})
        with build_opener(NoRedirect()).open(req,timeout=60) as res:
            row["http_status"]=res.status
            declared=res.headers.get("Content-Length")
            if res.status!=200 or res.headers.get("Content-Encoding","identity")!="identity":
                raise ValueError("unexpected response")
            if declared is not None and not 0<int(declared)<=cap:
                raise ValueError("declared cap")
            with part.open("xb") as f:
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
                raise ValueError("incomplete body")
        part.rename(path)
        row.update(bytes=size,sha256=sha.hexdigest(),file=path.name)
        return path
    except HTTPError as exc:
        row["http_status"]=exc.code
        raise
    finally:
        part.unlink(missing_ok=True)


def native_root(item):
    # Use only explicit HTTPS native service hrefs in public STAC.
    for key, asset in item.get("assets",{}).items():
        if "native" not in key.lower() and "original" not in key.lower():
            continue
        href=asset.get("href","")
        if safe(href):
            return href.rstrip("/")
    return None


def choose(index,root):
    lines=[line for line in index.read_text(encoding="utf-8-sig").splitlines() if line and not line.startswith("#")]
    if not lines:
        return []
    reader=csv.DictReader(io.StringIO("\n".join(lines)))
    matches=[]
    for row in reader:
        name=(row.get("file_name") or row.get("fileName") or "").strip()
        if not STATION.search(name) or not name.endswith(".nc"):
            continue
        # Do not download files whose index does not establish event coverage.
        start=(row.get("time_coverage_start") or "").strip()
        end=(row.get("time_coverage_end") or "").strip()
        if not start or not end or start[:10]>"2025-10-09" or end[:10]<"2025-10-15":
            continue
        if name.startswith("https://"):
            url=name
        else:
            rel=name.removeprefix("./")
            # Product-relative paths and simple history paths only.
            if rel.startswith("history/"):
                url=root.removesuffix("/history")+"/"+rel
            else:
                marker="/native/"+PRODUCT+"/"
                if marker not in rel:
                    # Some indexes are relative to dataset history directory.
                    if rel.startswith(("MO/","IR/","MED/","IBI/")):
                        url=root+"/"+rel
                        if safe(url) and url.startswith(root+"/"):
                            matches.append({"url":url,"start":start,"end":end,"index_row":row})
                    continue
                prefix=root.split(marker)[0]
                url=prefix+marker+rel.split(marker,1)[1]
        if safe(url) and url.startswith(root+"/") and url.split("/")[-1].endswith(".nc"):
            matches.append({"url":url,"start":start,"end":end,"index_row":row})
    return matches


def capture(out, report):
    url=STAC+"product.stac.json"
    prod=json.loads(get(url,out/"product.stac.json",4*MIB,report,True).read_bytes())
    for i,ds in enumerate(DATASETS):
        links=[urljoin(url,l["href"]) for l in prod.get("links",[])
               if l.get("rel")=="item" and ds in l.get("href","")]
        # Multiple versioned items: choose latest version by explicit catalogue path.
        links=sorted(set(x for x in links if safe(x,True)),reverse=True)
        if not links:
            report["datasets"].append({"dataset":ds,"state":"NO_ITEM"})
            continue
        item=json.loads(get(links[0],out/f"dataset{i}.stac.json",4*MIB,report,True).read_bytes())
        root=native_root(item)
        record={"dataset":ds,"item":links[0],"assets":sorted(item.get("assets",{})),"native_root":root}
        report["datasets"].append(record)
        if not root:
            record["state"]="NO_PUBLIC_NATIVE_HREF"
            continue
        try:
            index=get(root.removesuffix("/history")+"/index_history.txt",out/f"index{i}.txt",16*MIB,report)
        except HTTPError:
            record["state"]="INDEX_UNAVAILABLE"
            continue
        matches=choose(index,root)
        record["matches"]=matches
        if len(matches)!=1:
            record["state"]="NO_UNIQUE_IBIZA_EVENT_FILE"
            continue
        obj=matches[0]["url"]
        dst=get(obj,out/f"ibiza{i}.nc",64*MIB,report)
        if not nc_signature(dst):
            raise ValueError("container signature")
        record["state"]="NATIVE_FILE_RECEIVED_SEMANTIC_QC_PENDING"
    report["state"]="NATIVE_FILE_RECEIVED_SEMANTIC_QC_PENDING" if any(x.get("state")=="NATIVE_FILE_RECEIVED_SEMANTIC_QC_PENDING" for x in report["datasets"]) else "NO_NATIVE_FILE"


# Exact paths from the verified native indexes, not filename guesses.
EXACT = (
    ("tide_surge", "https://s3.waw3-1.cloudferro.com/mdl-native-03/native/INSITU_GLO_PHY_SSH_DISCRETE_MY_013_053/cmems_obs-ins_eur_phy-ssh_my_tide-surge_PT1H-m_202611/history/TG/IR_TS_TG_IbizaTG_60minute.nc",
     "26912328f428524a9f76918676066356cd51cc30bc5686ffaa7b7f2506ddf17e"),
    ("hourly", "https://s3.waw3-1.cloudferro.com/mdl-native-03/native/INSITU_GLO_PHY_SSH_DISCRETE_MY_013_053/cmems_obs-ins_glo_phy-ssh_my_na_PT1H_202411/history/TG/IR_TS_TG_IbizaTG_60minute.nc",
     "b371498145b459a426bbb734ab9666bda07c2f7db42544981a875f384436aa8e"),
)


def capture_exact(out, report):
    for name,url,index_sha in EXACT:
        row={"dataset":name,"index_sha256":index_sha,"state":"UNKNOWN"}
        report["datasets"].append(row)
        try:
            dst=get(url,out/(name+".nc"),64*MIB,report)
            if not nc_signature(dst):
                raise ValueError("container signature")
            row["state"]="NATIVE_FILE_RECEIVED_SEMANTIC_QC_PENDING"
        except Exception as exc:
            row["error_type"]=type(exc).__name__
    report["state"]="NATIVE_FILE_RECEIVED_SEMANTIC_QC_PENDING" if all(x["state"]=="NATIVE_FILE_RECEIVED_SEMANTIC_QC_PENDING" for x in report["datasets"]) else "INCOMPLETE_NATIVE_FILES"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--execute",action="store_true")
    a=p.parse_args()
    if not a.execute:
        print("PLAN_ONLY")
        return 0
    a.out.mkdir(parents=True,exist_ok=False)
    r={"schema":"alice17-ibiza-tg/1","attempts":[],"datasets":[],"state":"UNKNOWN","operational":False,"physical_validation":False,"ledger_eligible":False}
    try:
        capture_exact(a.out,r)
    except Exception as exc:
        r["error_type"]=type(exc).__name__
    (a.out/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
    print(r["state"])
    return int(r["state"]!="NATIVE_FILE_RECEIVED_SEMANTIC_QC_PENDING")


if __name__=="__main__":
    raise SystemExit(main())
