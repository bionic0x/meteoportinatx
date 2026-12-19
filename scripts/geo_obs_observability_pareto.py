#!/usr/bin/env python3
"""Read-only aggregation of authenticated observability receipts. No gate tuning."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import zipfile

SITES=("masella","la-molina","grandvalira")
DATES={"development":("2026-12-07","2026-12-15"),"holdout":("2026-12-05","2026-12-10","2026-12-12")}
CLASSES={"development":"RETROSPECTIVE_DEVELOPMENT_ONLY","holdout":"RETROSPECTIVE_HELD_OUT_DATES"}
GATES=("all_domain","illuminated","illuminated_or_marginal","illuminated_open","illuminated_open_low_range")
FIELDS=("area_m2","qa03_area_m2","qa01_area_m2")
RADII=("5000","10000")

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def close(a,b):
    return math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-4)

def load_archive(path,expected_sha,cohort):
    raw=path.read_bytes()
    if sha(raw)!=expected_sha or len(raw)>2_000_000:
        raise ValueError("archive identity or size")
    rows=[]
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or len(names)>4 or any(i.file_size>2_000_000 for i in z.infolist()) or z.testzip() is not None:
            raise ValueError("archive structure or CRC")
        checks={}
        for line in z.read("SHA256SUMS.txt").decode().splitlines():
            h,n=line.split()
            if n in checks or n not in names or not n.endswith(".json"):
                raise ValueError("unexpected checksum entry")
            checks[n]=h
        if set(checks)!={n for n in names if n!="SHA256SUMS.txt"}:
            raise ValueError("missing checksum")
        for n,h in checks.items():
            b=z.read(n);r=json.loads(b)
            if sha(b)!=h:
                raise ValueError("file checksum mismatch")
            digest=r.pop("sha256_receipt")
            if sha(json.dumps(r,sort_keys=True,separators=(",",":"),allow_nan=False).encode())!=digest:
                raise ValueError("canonical receipt checksum mismatch")
            if r["site"] not in SITES or r["date"] not in DATES[cohort] or n!=r["date"]+".json":
                raise ValueError("cohort identity mismatch")
            if r.get("gate")!="COMPLETE_DIAGNOSTIC":
                rows.append({"site":r["site"],"date":r["date"],"status":"FAILED_RECEIPT","source_sha256":digest})
                continue
            e=r["extra_diagnostic"]
            if e["validation_class"]!=CLASSES[cohort] or r.get("ledger_eligible") is not False or r.get("is_synthetic") is not False:
                raise ValueError("invalid cohort or evidence class")
            if cohort=="holdout" and r.get("gate_source_git_blob")!="ec80fcb131f242f92879eb92104fffc0a63d373c":
                raise ValueError("holdout gate hash changed")
            if set(e["radii"])!=set(RADII):
                raise ValueError("unexpected radii")
            for v in e["radii"].values():
                if set(v["gates"])!=set(GATES):
                    raise ValueError("gate set changed")
                for f,base in zip(FIELDS,("domain_area_m2","qa03_area_m2","qa01_area_m2")):
                    if not close(sum(x[f] for x in v["strata"]),v[base]) or not close(v["gates"]["all_domain"][f],v[base]):
                        raise ValueError("area partition mismatch")
                for g in v["gates"].values():
                    a,j,s=(g[f] for f in FIELDS)
                    if not all(math.isfinite(x) and x>=0 for x in (a,j,s)) or j>a+1e-4 or s>j+1e-4 or a>v["domain_area_m2"]+1e-4 or s>v["qa01_area_m2"]+1e-4:
                        raise ValueError("invalid candidate areas")
            rows.append({"site":r["site"],"date":r["date"],"status":"PASS","source_sha256":digest,
                         "radii":e["radii"],"radius_class_change_area_m2":e["radius_class_change_area_m2"]})
    return rows

def pct(a,b):
    return 100*a/b if b else None

def frontier(gates):
    # Maximize purity and recall. Coverage is reported, not optimized a third time.
    valid={k:(g["purity_pct"],g["recall_pct"]) for k,g in gates.items() if g["purity_pct"] is not None and g["recall_pct"] is not None}
    return [k for k,(p,r) in valid.items() if not any(k!=l and q>=p-1e-9 and s>=r-1e-9 and (q>p+1e-9 or s>r+1e-9) for l,(q,s) in valid.items())]

def aggregate(rows,radius):
    rs=[r["radii"][radius] for r in rows if r["status"]=="PASS"]
    if not rs:
        return None
    total=sum(r["domain_area_m2"] for r in rs);positive=sum(r["qa01_area_m2"] for r in rs)
    gates={}
    for k in GATES:
        a,j,s=(sum(r["gates"][k][f] for r in rs) for f in FIELDS)
        gates[k]={"area_m2":a,"qa03_area_m2":j,"qa01_area_m2":s,
                  "coverage_pct":pct(a,total),"purity_pct":pct(s,a),"qa03_availability_pct":pct(j,a),"survival_pct":pct(s,j),
                  "recall_pct":pct(s,positive),"excluded_qa01_area_m2":max(0.,positive-s)}
    return {"site_dates":len(rs),"domain_area_m2":total,"qa01_area_m2":positive,"gates":gates,"pareto":frontier(gates)}

def report(rows,cohort):
    ids=[(r["site"],r["date"]) for r in rows]
    if len(ids)!=len(set(ids)):
        raise ValueError("duplicate site-date")
    expected={(s,d) for s in SITES for d in DATES[cohort]}
    got={(r["site"],r["date"]) for r in rows if r["status"]=="PASS"}
    out={"schema":"geo-obs-observability-pareto/0.1","cohort":cohort,
         "status":"COMPLETE" if got==expected else "PARTIAL","expected":len(expected),"passed":len(got),
         "missing_or_failed":[list(x) for x in sorted(expected-got)],"ledger_eligible":False,
         "sources":[{k:r[k] for k in ("site","date","status","source_sha256")} for r in rows],"radii":{}}
    for radius in RADII:
        sites={s:aggregate([r for r in rows if r["site"]==s],radius) for s in SITES}
        dates={d:aggregate([r for r in rows if r["date"]==d],radius) for d in DATES[cohort]}
        # Macro-average observed group ratios; zero is meaningful, null is not.
        def macro(groups):
            result={}
            for k in GATES:
                result[k]={}
                for f in ("coverage_pct","purity_pct","recall_pct","qa03_availability_pct","survival_pct"):
                    vals=[v["gates"][k][f] for v in groups.values() if v is not None and v["gates"][k][f] is not None]
                    result[k][f]=sum(vals)/len(vals) if vals else None
                    result[k][f+"_groups"]=len(vals)
            return result
        out["radii"][radius]={"pooled":aggregate(rows,radius),"sites":sites,"dates":dates,"equal_available_site":macro(sites),"equal_available_date":macro(dates),
                              "site_dates":{r["site"]+"/"+r["date"]:aggregate([r],radius) for r in rows if r["status"]=="PASS"}}
    return out

def self_test():
    assert frontier({"a":{"purity_pct":60,"recall_pct":80},"b":{"purity_pct":50,"recall_pct":70},"c":{"purity_pct":70,"recall_pct":50},"d":{"purity_pct":None,"recall_pct":0}})==["a","c"]
    assert report([],"holdout")["status"]=="PARTIAL"
    assert report([],"holdout")["radii"]["10000"]["pooled"] is None
    assert pct(0,100)==0 and pct(0,0) is None
    assert report([],"holdout")["radii"]["10000"]["equal_available_date"]["all_domain"]["recall_pct_groups"]==0
    print("Pareto dominance and missing-support tests PASS")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true");p.add_argument("--cohort",choices=DATES)
    p.add_argument("--archive",nargs=2,action="append",default=[],metavar=("ZIP","SHA256"));p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:
        self_test();return 0
    if not a.cohort or not a.archive or not a.out:
        p.error("cohort, pinned ZIP(s), and out required")
    rows=[]
    for path,digest in a.archive:
        rows.extend(load_archive(Path(path),digest,a.cohort))
    r=report(rows,a.cohort)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    print(r["status"],r["passed"],"/",r["expected"])
    return 0
if __name__=="__main__":
    raise SystemExit(main())
