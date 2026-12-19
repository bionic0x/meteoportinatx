#!/usr/bin/env python3
"""Frozen public metadata and abstention audit. No raster reads, no credentials."""
import argparse
from datetime import datetime, timedelta
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen
import zipfile

BASE="https://earth-search.aws.element84.com/v1"
COLLECTIONS=("sentinel-2-l2a","sentinel-2-c1-l2a","sentinel-2-pre-c1-l2a")
PARENTS=("S2A_MSIL2A_20210102T104441_N0500_R008_T31TDG_20230403T191215",
         "S2B_MSIL2A_20240102T104349_N0510_R008_T31TDG_20240102T120652",
         "S2A_MSIL2A_20250101T104441_N0511_R008_T31TDG_20250101T163700")
AOIS={"T31TDG":(1.8988,42.3434,1.9110,42.3527),
      "T31TCH":(1.6656,42.5441,1.6778,42.5534)}
PATTERN=re.compile(r"S2[A-D]_MSIL2A_\d{8}T\d{6}_N\d{4}_R\d{3}_T\d{2}[A-Z]{3}_\d{8}T\d{6}")
MAX_BYTES=4*1024*1024
def sha(x):return hashlib.sha256(x).hexdigest()
def canonical(d):return json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def key(name):
    x=name.split("_")
    return (x[0],x[2],x[4],x[5])
def product(feature):
    p=feature["properties"]
    names={m.group() for k,v in p.items() if isinstance(v,str) and ("product" in k.lower() or "granule" in k.lower()) for m in PATTERN.finditer(v)}
    return next(iter(names)) if len(names)==1 else None
def lookup(collection,day,end,tile,out,label):
    url=BASE+"/search?"+urlencode({"collections":collection,"bbox":",".join(map(str,AOIS[tile])),
      "datetime":day+"T00:00:00Z/"+end+"T00:00:00Z","limit":100})
    initial=url
    expected=parse_qs(urlsplit(url).query)
    rows=[];pages=[];seen=set();visited=set()
    for page in range(3):
        q=urlsplit(url)
        filters=parse_qs(q.query)
        if q.scheme!="https" or q.netloc!="earth-search.aws.element84.com" or q.path!="/v1/search" or {k:v for k,v in filters.items() if k!="next"}!=expected or url in visited:
            raise ValueError("unexpected or repeated pagination link")
        visited.add(url)
        with urlopen(Request(url,headers={"User-Agent":"MeteoPortinatx research"}),timeout=25) as r:
            if urlsplit(r.geturl()).hostname!="earth-search.aws.element84.com" or r.status!=200:raise ValueError("unexpected source")
            raw=r.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError("metadata cap")
        filename=label+f"-p{page+1}.json"
        (out/filename).write_bytes(raw)
        d=json.loads(raw)
        features=d["features"]
        if d.get("type")!="FeatureCollection" or len(features)>100:raise ValueError("invalid catalogue page")
        ctx=d.get("context",{})
        if "returned" in ctx and ctx["returned"]!=len(features):raise ValueError("page count mismatch")
        pages.append({"file":filename,"url":url,"sha256":sha(raw),"bytes":len(raw),"returned":len(features),"context":ctx})
        for f in features:
            if f["collection"]!=collection or f["id"] in seen:raise ValueError("collection or duplicate item mismatch")
            seen.add(f["id"])
            n=product(f)
            rows.append({"id":f["id"],"product":n,"datetime":f["properties"].get("datetime"),
                         "granule":f["properties"].get("s2:granule_id"),
                         "baseline":f["properties"].get("s2:processing_baseline"),
                         "assets":sorted(k for k in f.get("assets",{}) if k in ("cloud","snow","scl","granule_metadata","product_metadata"))})
        links=[x for x in d["links"] if x.get("rel")=="next"]
        if not links:
            matched=pages[0]["context"].get("matched")
            if matched is not None and matched!=len(rows):raise ValueError("matched count mismatch")
            return {"collection":collection,"url":initial,"pages":pages,"rows":rows}
        if len(links)!=1 or links[0].get("method","GET")!="GET" or not features:raise ValueError("ambiguous pagination")
        url=links[0]["href"]
    raise ValueError("pagination budget exceeded")

def query(out):
    result={"scope":"public metadata only","exact":[],"seasonal":[],"physical_validation":False,"ledger_eligible":False}
    failed=False
    for i,name in enumerate(PARENTS):
        day=datetime.strptime(name.split("_")[2][:8],"%Y%m%d").date()
        for c in COLLECTIONS:
            try:
                r=lookup(c,str(day),str(day+timedelta(days=1)),key(name)[3],out,f"exact-{i}-{c}")
                r["matches"]=[x for x in r["rows"] if x["product"] and key(x["product"])==key(name)]
                r["unresolved_product_identity"]=sum(x["product"] is None for x in r["rows"])
                r["original"]=name
                result["exact"].append(r)
            except Exception as e:
                failed=True
                result["exact"].append({"original":name,"collection":c,"status":"UNKNOWN","error":type(e).__name__+": "+str(e)[:200]})
    # Fixed retrospective seasonal inventory, no snow/cloud filtering or substitution.
    # Altitude strata and regimes require independent DEM/met data, not catalogue cloud percentages.
    for tile in AOIS:
        for month in (1,4,7,10):
            day=f"2025-{month:02d}-01";end=f"2025-{month:02d}-08"
            try:
                r=lookup("sentinel-2-c1-l2a",day,end,tile,out,f"season-{tile}-{month:02d}")
                candidates=sorted({x["product"] for x in r["rows"] if x["product"] and key(x["product"])[3]==tile and key(x["product"]) not in {key(p) for p in PARENTS}},key=lambda n:(n.split("_")[2],n))
                r.update(tile=tile,window=[day,end],selection=candidates[0] if candidates else None,
                         unresolved_product_identity=sum(x["product"] is None for x in r["rows"]))
                result["seasonal"].append(r)
            except Exception as e:
                failed=True
                result["seasonal"].append({"tile":tile,"window":[day,end],"status":"UNKNOWN","error":type(e).__name__+": "+str(e)[:200]})
    result["status"]="PARTIAL_OR_BLOCKED" if failed else "CATALOGUE_COMPLETE"
    result["sha256_receipt"]=sha(canonical(result))
    (out/"catalogue-receipt.json").write_bytes(canonical(result))
    print(result["status"],"exact queries",len(result["exact"]),"seasonal queries",len(result["seasonal"]))
    return int(failed)*2
def coverage(out):
    raw=subprocess.run(["gh","api","repos/bionic0x/meteoportinatx/actions/artifacts/17335529144/zip"],check=True,stdout=subprocess.PIPE,timeout=30).stdout
    assert len(raw)==2329 and sha(raw)=="45316374a1a5579cd569f9f65a317fc2dbf4e2a0ee48b3bc2482bab74107793d"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist()==["cloud-admissibility.json"] and z.testzip() is None
        d=json.loads(z.read(z.namelist()[0]))
    h=d.pop("sha256_receipt")
    assert h=="23804a12e6aa4a660be74095201d75594bc24ee68f0795e334dfbd45d62e7b70" and h==sha(canonical(d))
    assert d["status"]=="REAL_CLD_REPLAY" and d["physical_validation"] is False
    rows=[]
    for x in d["cases"]:
        a=x["diagnostic"]["raw"];b=x["diagnostic"]["thresholds"]["20"]["scl_and_clear_halo"]
        assert a["support"]==b["support"]+b["excluded"]==2500
        assert b==x["diagnostic"]["scl_terrestrial"]
        rows.append({"case":x["case"],"total":2500,"support":b["support"],"abstain":b["excluded"],
                     "raw_disagreement":a["fp"]+a["fn"],"gated_disagreement":b["fp"]+b["fn"]})
    total={k:sum(r[k] for r in rows) for k in ("total","support","abstain","raw_disagreement","gated_disagreement")}
    assert total=={"total":7500,"support":1869,"abstain":5631,"raw_disagreement":1892,"gated_disagreement":55}
    n=total["total"];a=total["abstain"];e=total["gated_disagreement"];r=total["raw_disagreement"]
    result={"source_receipt_sha256":h,"rows":rows,"totals":total,"coverage":total["support"]/n,
            "break_even_lambda":(r-e)/a,"loss_curve":[{"lambda":v,"raw":r/n,"gated":(e+v*a)/n} for v in (0,.25,.5,.75,1)],
            "common_support_predictions_identical":True,"physical_validation":False,"ledger_eligible":False,
            "support_note":"Internal SCL comparison. Fixed decision rule on shared support, no tuning."}
    result["sha256_receipt"]=sha(canonical(result))
    (out/"coverage-receipt.json").write_bytes(canonical(result))
    print("Coverage audit PASS",total)
def selftest():
    assert key(PARENTS[0])==key(PARENTS[0].replace("N0500","N0300"))
    assert key(PARENTS[0])!=key(PARENTS[1])
    assert product({"properties":{"s2:product_uri":PARENTS[0]+".SAFE"}})==PARENTS[0]
    assert product({"properties":{"s2:product_uri":PARENTS[0],"s2:product_id":PARENTS[1]}}) is None
    print("Exact identity and ambiguity tests PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=("catalogue","coverage","test"),required=True)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.mode=="test":selftest()
    else:
        a.out.mkdir(parents=True,exist_ok=False)
        if a.mode=="coverage":coverage(a.out)
        else:raise SystemExit(query(a.out))
