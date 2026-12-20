#!/usr/bin/env python3
"""Mask intersections: exact when pixel evidence exists, bounds otherwise."""
import argparse
import math
import json
from pathlib import Path
import subprocess
from geo_obs_mask_archive_audit import PINS, inspect, canonical, sha


def bounds(a,b,total):
    if not all(type(v) in (float,int) and math.isfinite(v) for v in (a,b,total)) or not 0<=a<=total+1e-5 or not 0<=b<=total+1e-5:
        raise ValueError("invalid marginal areas")
    return max(0.,a+b-total),min(a,b)


def marginal_audit():
    rows=[]
    for p in PINS:
        raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{p[0]}/zip"],capture_output=True,check=True,timeout=30).stdout
        d=inspect(raw,p)
        intervals=[]
        for x in d["strata"]:
            cld=math.fsum(v for k,v in x["cld_raw_code_area_m2"].items() if int(k)!=0)
            intervals.append(bounds(x["joint_qa01_area_m2"],cld,x["area_m2"]))
        rows.append({"site":d["site"],"date":d["date"],"original_zip_sha256":p[2],
                     "domain_m2":d["domain_area_m2"],"qa01_cld_nonzero_min_m2":math.fsum(v[0] for v in intervals),
                     "qa01_cld_nonzero_max_m2":math.fsum(v[1] for v in intervals)})
    total=math.fsum(x["domain_m2"] for x in rows)
    return {"schema":"geo-obs-mask-intersection-bounds/0.1","ledger_eligible":False,
            "physical_validation":False,"rows":rows,
            "intersection_pct_domain_bounds":[100*math.fsum(x[k] for x in rows)/total for k in ("qa01_cld_nonzero_min_m2","qa01_cld_nonzero_max_m2")],
            "scope":"Frechet bounds summed within mutually exclusive strata; not per-pixel overlap or cloud truth."}


def pixel_masks(records,grid_id,expected_grid_id):
    """Aligned native-support fixture or externally verified arrays only.
    CLD nonzero is a code indicator, never automatically cloud. SCL is categorical.
    TCD known requires complete support and numeric 0..100. No resampling here."""
    if grid_id!=expected_grid_id or not grid_id or not records:
        raise ValueError("unaligned or empty support")
    totals={k:0. for k in ("domain","eligible","tcd_known","cld_known","scl_known","qa01","joint_known","joint_usable","cld_nonzero_qa01")}
    seen=set()
    for r in records:
        key=r["cell_id"];a=r["area_m2"]
        if key in seen or not isinstance(key,str) or not key or not math.isfinite(a) or a<=0 or type(r["eligible"]) is not bool:
            raise ValueError("bad pixel support")
        seen.add(key);totals["domain"]+=a
        if not r["eligible"]:continue
        totals["eligible"]+=a
        t,c,s,og,toc,qg,qt=(r.get(k) for k in ("tcd","cld","scl","fsc_og","fsc_toc","qa_og","qa_toc"))
        for v in (c,s,og,toc,qg,qt):
            if v is not None and (type(v) is not int or not 0<=v<=255):
                raise ValueError("bad native categorical/integer code")
        if t is not None and (type(t) not in (int,float) or not math.isfinite(t) or not 0<=t<=100):
            raise ValueError("TCD numeric percent or null only")
        tk=t is not None and r.get("tcd_full_support") is True
        ck=c is not None and c!=255
        sk=s is not None and 1<=s<=11
        qa=all(v is not None for v in (og,toc,qg,qt)) and og<=100 and toc<=100 and qg<=1 and qt<=1
        for k,ok in (("tcd_known",tk),("cld_known",ck),("scl_known",sk),("qa01",qa),
                     ("joint_known",tk and ck and sk),("joint_usable",tk and ck and sk and qa and s in (4,5,11)),
                     ("cld_nonzero_qa01",ck and c!=0 and qa)):
            if ok:totals[k]+=a
    return {"areas_m2":totals,"joint_usable_pct_eligible":100*totals["joint_usable"]/totals["eligible"] if totals["eligible"] else None,
            "ledger_eligible":False,"physical_validation":False,
            "note":"Diagnostic support only; no CLD code promoted to cloud/no-cloud, no SCL class treated as truth."}


def self_test():
    assert bounds(40,20,100)==(0,20) and bounds(80,60,100)==(40,60)
    p={"cell_id":"a","area_m2":100.,"eligible":True,"tcd":0,"tcd_full_support":True,
       "cld":0,"scl":11,"fsc_og":0,"fsc_toc":0,"qa_og":0,"qa_toc":1}
    q=dict(p,cell_id="b",tcd_full_support=False,cld=255,scl=0)
    r=pixel_masks([p,q],"native","native")
    assert r["areas_m2"]["qa01"]==200 and r["areas_m2"]["joint_usable"]==100
    assert r["joint_usable_pct_eligible"]==50
    for bad in ([p,p],[dict(p,scl=256)]):
        try:pixel_masks(bad,"native","native")
        except ValueError:pass
        else:raise AssertionError("invalid pixel admitted")
    print("Mask intersection bounds, missingness and categorical grid controls PASS")


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:
        self_test();return 0
    if not a.out:p.error("--out required")
    r=marginal_audit();r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    print("QA01 intersect nonzero CLD percent bounds",r["intersection_pct_domain_bounds"])
    return 0


if __name__=="__main__":
    raise SystemExit(main())
