#!/usr/bin/env python3
"""Independent aggregate re-audit of six original FSC/TCD/CLD/QA receipts."""
import argparse
from collections import defaultdict
import hashlib
import io
import json
import math
from pathlib import Path
import subprocess
import zipfile

PINS=[
 (17318764128,6413,"7aeaa8dd5c7cfcfaf08c7e2836ec5c0137fdf2ae3d0aa99d6b021d68e34baefa","74c2d2feabb5ce9da7667f2a29abe68526c477c2d92ad52f8fecfa80ec86327e","grandvalira","2026-12-15"),
 (17319008765,6267,"9bdcadb2aeede4fc41f903a9d17164c0a4463914268a7af9b72bf47251168ed7","b00394c13f8d7ba1b6b7324bc4e44f164860de0c0c7f9246bb7c02bafc841375","la-molina","2026-12-07"),
 (17319167614,6784,"275fb9bbd51b8383ade2b69a6c30f5399abcc6b9f9e59c5cd6f00f84d7d562ca","112008d45b465f78b58c63b17ae0289a86af5265c38f1be8322abd64c361fde9","grandvalira","2026-12-07"),
 (17319475700,5124,"0ead9c38054c85cc58353bd8ed550850b4e7d2c0b63281dd5203e439c014f146","d0e8683a1c96253f386e002a93572073a4566833b8c1f8e24e2624822c7d2d81","masella","2026-12-15"),
 (17319546531,5763,"89f9370f92ac90d07f2a52bbb139ac228f8308e97156b4d9cb4ea4e601677fb6","6a73df00322dd07ef0484d4c5de6578e201cd2ef65b0299ce8d266c24cd36e8e","la-molina","2026-12-15"),
 (17319595411,5809,"470dd0ebc1824b7e518208a790860a1eaf4577285d5577ae5d79aede9fcacde3","08bbc98aa676a083bd358937298d8b23a18c5d5afba38e1551607f623eb62b65","masella","2026-12-07")]
GEOM={"masella":"a3103c0092aa506a6447caf480b9cc8ca6f2e543","la-molina":"cdb3c4cfc1035d12b3d4099c272229ceef375384","grandvalira":"36b6df6bde2cdbf3bf6f1865224ef3622a4e7e62"}
KEYS=("area_m2","joint_qa03_area_m2","joint_qa01_area_m2")
AXES=("shade","tcd_stratum","heterogeneity")
LABELS={"shade":{"hillshade","no_hillshade","flag_unknown"},"tcd_stratum":{"open","mixed","forested","dense","unknown"},"heterogeneity":{"range_lt40","range_ge40","range_unknown"}}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(d):
    return json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()


def near(a,b):
    if not math.isclose(a,b,abs_tol=1e-4,rel_tol=1e-9):
        raise ValueError("area partition mismatch")


def triple(r):
    a,b,c=(r[k] for k in KEYS)
    if not all(type(v) in (float,int) and math.isfinite(v) for v in (a,b,c)) or c<0 or c>b+1e-5 or b>a+1e-5:
        raise ValueError("inconsistent QA area")
    return a,b,c


def inspect(raw,pin):
    aid,size,h,rh,site,date=pin
    if len(raw)!=size or sha(raw)!=h:
        raise ValueError("wrong original ZIP")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sorted(z.namelist())!=["SHA256SUMS.txt","receipt.json"] or sum(i.file_size for i in z.infolist())>512*1024 or z.testzip() is not None:
            raise ValueError("ZIP inventory/CRC")
        rr=z.read("receipt.json")
        if z.read("SHA256SUMS.txt").decode().split()!=[sha(rr),"receipt.json"]:
            raise ValueError("internal file hash")
    d=json.loads(rr);claim=d.pop("sha256_receipt")
    if claim!=rh or sha(canonical(d))!=rh or d["ledger_eligible"] is not False or d["is_synthetic"] is not False or d["gate"]!="COMPLETE_DIAGNOSTIC":
        raise ValueError("receipt identity")
    if (d["site"],d["date"])!=(site,date) or d["geometry"]["git_blob_sha1"]!=GEOM[site]:
        raise ValueError("geometry/cohort identity")
    if d["fsc_manifest_sha256"]!="9a2dbaf7b77392aa9d7507cddeb4aadea7ff12c8c37d1620008cf0d0142fd417" or d["tcd_manifest_sha256"]!="10921a7291b55570bb0c0533c869c5b33fa719d2a50b5d9d00f648d9f09fba91":
        raise ValueError("source manifest identity")
    required={"snow_ground","snow_canopy","ground_quality","canopy_quality","quality_flags","cloud"}
    if not required<=d["assets"].keys():
        raise ValueError("missing native role")
    for a in d["assets"].values():
        hashes=a["transfer_evidence"]["sha256_window_array_by_domain"]
        if site not in hashes or len(hashes[site])!=64:
            raise ValueError("missing native array digest")
    q=d["diagnostic"];total=q["domain_area_m2"]
    near(q["fsc_intersection_area_m2"],total);near(q["tcd_full_support_area_m2"],total)
    rows=q["strata"];ids=set()
    cld=defaultdict(float);flags=defaultdict(float)
    for x in rows:
        key=tuple(x[k] for k in AXES)
        if key in ids or any(v not in LABELS[k] for k,v in zip(AXES,key)):
            raise ValueError("invalid or duplicate stratum")
        ids.add(key);a,_,_=triple(x)
        for k,acc in (("cld_raw_code_area_m2",cld),("qaflags_raw_code_area_m2",flags)):
            h=x[k]
            if any(not str(code).isdigit() or not math.isfinite(v) or v<0 for code,v in h.items()):
                raise ValueError("invalid code area")
            near(math.fsum(h.values()),a)
            for code,v in h.items():acc[code]+=v
        for bit in range(5):
            expected=math.fsum(v for code,v in x["qaflags_raw_code_area_m2"].items() if int(code)<=31 and int(code)&(1<<bit))
            near(x["documented_flag_area_m2"][str(bit)],expected)
    target=(total,q["joint_qa03_area_m2"],q["joint_qa01_area_m2"])
    for k,v in zip(KEYS,target):near(math.fsum(x[k] for x in rows),v)
    near(math.fsum(cld.values()),total);near(math.fsum(flags.values()),total)
    if set(cld)!=set(q["raw_cld_code_area_m2"]):
        raise ValueError("CLD histogram mismatch")
    for k,v in cld.items():near(v,q["raw_cld_code_area_m2"][k])
    return {"artifact_id":aid,"zip_sha256":h,"receipt_sha256":rh,"site":site,"date":date,"product_id":d["sample"]["id"],
            "domain_area_m2":total,"qa03_area_m2":target[1],"qa01_area_m2":target[2],
            "qa01_pct_domain":100*target[2]/total,"strata":rows,"cld_codes":dict(cld),"flags":dict(flags)}


def pool(rows):
    if len(rows)!=6 or len({(x["site"],x["date"]) for x in rows})!=6:
        raise ValueError("cohort incomplete")
    strata={k:defaultdict(lambda:[0.,0.,0.]) for k in AXES}
    cld=defaultdict(float);flags=defaultdict(float)
    for row in rows:
        for x in row["strata"]:
            for k in AXES:
                v=strata[k][x[k]]
                for i,n in enumerate(triple(x)):v[i]+=n
        for k,acc in (("cld_codes",cld),("flags",flags)):
            for code,v in row[k].items():acc[code]+=v
    total=math.fsum(x["domain_area_m2"] for x in rows)
    qa03=math.fsum(x["qa03_area_m2"] for x in rows)
    qa01=math.fsum(x["qa01_area_m2"] for x in rows)
    return {"schema":"geo-obs-mask-aggregate-audit/0.1","ledger_eligible":False,"physical_validation":False,
            "status":"ORIGINAL_AGGREGATE_RECEIPTS_VERIFIED_NOT_RASTER_REPLAY",
            "domain_m2_dates":total,"qa03_m2_dates":qa03,"qa01_m2_dates":qa01,
            "qa01_pct_domain":100*qa01/total,"qa01_pct_qa03":100*qa01/qa03,
            "below_50pct_cases":sum(x["qa01_pct_domain"]<50 for x in rows),
            "strata":{k:{label:{"area_m2_dates":a,"qa03_m2_dates":b,"qa01_m2_dates":c,
                            "qa01_pct_stratum":100*c/a if a else None} for label,(a,b,c) in v.items()} for k,v in strata.items()},
            "cld_raw_code_m2_dates":dict(cld),"qaflags_raw_code_m2_dates":dict(flags),
            "cases":[{k:v for k,v in row.items() if k!="strata"} for row in rows],
            "limitations":["Six retrospective site-date aggregates, not independent outcomes.",
                           "QAFLAGS hillshade is an internal product flag, not causal independent DEM evidence.",
                           "CLD raw code histograms do not identify per-pixel QA joint intersections.",
                           "TCD native 10m in EPSG:3035 area-intersected into FSC 20m EPSG:32631 in original processing; raw arrays not stored in these ZIPs.",
                           "SCL pilot exact native contrast is separate; SCL/SNW/CLD pixel QA and cross-product co-registration not verified."]}


def run(root=None):
    rows=[]
    for pin in PINS:
        aid=pin[0]
        if root is None:
            raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{aid}/zip"],
                               capture_output=True,check=True,timeout=30).stdout
        else:
            raw=(root/f"fsc-tcd-{aid}.zip").read_bytes()
        rows.append(inspect(raw,pin))
    return pool(rows)


def self_test():
    assert len({(p[-2],p[-1]) for p in PINS})==6
    try:
        inspect(b"bad",PINS[0])
    except ValueError:
        pass
    else:
        raise AssertionError("changed original accepted")
    try:
        triple({"area_m2":100,"joint_qa03_area_m2":50,"joint_qa01_area_m2":60})
    except ValueError:
        pass
    else:
        raise AssertionError("inconsistent areas accepted")
    print("Mask archive identity and QA area rejection PASS")


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true")
    p.add_argument("--root",type=Path);p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:
        self_test();return 0
    if not a.out:
        p.error("--out required")
    d=run(a.root);d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(d,f,indent=2,allow_nan=False);f.write("\n")
    print("Frozen mask aggregate",d["qa01_pct_domain"],"cases below 50%",d["below_50pct_cases"])
    return 0


if __name__=="__main__":
    raise SystemExit(main())
