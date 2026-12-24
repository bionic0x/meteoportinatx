"""Compare fixed and adaptive SLR on identical frozen native mass support."""
import argparse
from datetime import timedelta
from hashlib import sha256
import json
import math
from pathlib import Path
import zipfile

from arome_native_snow_series import CYCLE, INIT, POINTS
from arome_native_thermal_slr import slr_profile

PINS={"thermal":(49767415,"27a606caa91431f0e995500d6581412de9c2e520da73f6b6688bbb83de8ffebc","receipt.json"),
      "mass":(12392,"02776207bdc3a1cca72a58f3cbb33c82f38d8844cebad6899d6e5fcfa4e92799","arome-packing-shadow.json")}
RATIOS=(5,10,15,20)
LEAD=6


def read(path,key):
    size,digest,member=PINS[key]
    with path.open("rb") as f:
        h=sha256()
        for block in iter(lambda:f.read(1024**2),b""):
            h.update(block)
    if path.stat().st_size!=size or h.hexdigest()!=digest:
        raise ValueError("archive identity")
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise ValueError("archive CRC")
        return json.loads(z.read(member))


def distance(a,b):
    if len(a)!=2 or len(b)!=2:
        raise ValueError("bad cell location")
    return 111.2*math.hypot(a[0]-b[0],(a[1]-b[1])*math.cos(math.radians((a[0]+b[0])/2)))


def compare_point(native,profiles):
    report={"state":"UNKNOWN","expected_hours":LEAD,"valid_hours":0,"intervals":[],
            "fixed_total_cm":None,"adaptive_sensitivity_total_cm":None,
            "terrain_equivalence":False,"operational_depth_cm":None}
    if [r.get("lead") for r in profiles]!=list(range(LEAD+1)):
        return report|{"reason":"PROFILE_LABELS"}
    for i in range(1,LEAD+1):
        m=native["intervals"][i-1]
        left,right=profiles[i-1:i+1]
        row={"lead":i,"state":"UNKNOWN"}
        report["intervals"].append(row)
        start=(INIT+timedelta(hours=i-1)).isoformat()
        end=(INIT+timedelta(hours=i)).isoformat()
        if (m.get("state")!="VERIFIED" or m.get("start_utc")!=start or m.get("end_utc")!=end
                or left.get("valid_utc")!=start or right.get("valid_utc")!=end
                or left.get("state")!="EXPERIMENTAL" or right.get("state")!="EXPERIMENTAL"):
            row["reason"]="MISSING_COMMON_SUPPORT";continue
        ratios=[]
        for v in (left,right):
            profile=v["profile"]
            rec=slr_profile(profile.get("sp"),profile.get("t2m"),
                            {int(p):x for p,x in profile["levels"].items()})
            if rec.get("slr")!=v.get("slr") or rec["state"]!="EXPERIMENTAL":
                raise ValueError("profile replay differs")
            ratios.append(rec["slr"])
        cell=left["profile"]["cell"]
        if cell!=right["profile"]["cell"]:
            row["reason"]="PROFILE_CELL_CHANGED";continue
        dist=distance(m["cell"],cell)
        if not math.isfinite(dist) or dist>4:
            row["reason"]="GRID_DISTANCE";continue
        mass=m["kg_m2"]
        if type(mass) not in (int,float) or not math.isfinite(mass) or mass<0:
            row["reason"]="MASS_INVALID";continue
        avg=sum(ratios)/2
        row.update(state="CROSS_GRID_SENSITIVITY_ONLY",start_utc=start,end_utc=end,
                   mass_kg_m2=mass,slr_endpoints=ratios,slr_mean=avg,
                   mass_cell=m["cell"],thermal_cell=cell,cell_distance_km=dist,
                   fixed_cm={str(r):mass*r/10 for r in RATIOS},adaptive_cm=mass*avg/10)
    good=[r for r in report["intervals"] if r["state"]=="CROSS_GRID_SENSITIVITY_ONLY"]
    report["valid_hours"]=len(good)
    if len(good)==LEAD:
        report.update(state="EXPERIMENTAL_SENSITIVITY",mass_kg_m2=math.fsum(r["mass_kg_m2"] for r in good),
                      fixed_total_cm={str(k):math.fsum(r["fixed_cm"][str(k)] for r in good) for k in RATIOS},
                      adaptive_sensitivity_total_cm=math.fsum(r["adaptive_cm"] for r in good),
                      max_cell_distance_km=max(r["cell_distance_km"] for r in good))
    return report


def run(thermal,mass):
    if thermal["cycle"]!=CYCLE or mass["cycle"]!=CYCLE or thermal["verified_profiles"]!=28 or mass["replay_equal"] is not True:
        raise ValueError("unverified source")
    return {"schema":"arome-slr-cross-grid-shadow/1","cycle":CYCLE,"operational":False,
            "skill_verified":False,"depth_prediction_verified":False,
            "thermal_archive_sha256":PINS["thermal"][1],"mass_archive_sha256":PINS["mass"][1],
            "note":"Endpoint mean SLR is an unweighted time approximation. Thermal 0.025 and mass 0.01 cells differ; native terrain height equivalence not proven. Sensitivity only, not a snowfall depth forecast.",
            "points":{p:compare_point(mass["mass"][p],thermal["points"][p]) for p in POINTS}}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("thermal","mass","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    report=run(read(a.thermal,"thermal"),read(a.mass,"mass"))
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({**report,"points":{p:{k:v for k,v in x.items() if k!="intervals"} for p,x in report["points"].items()}},allow_nan=False))
