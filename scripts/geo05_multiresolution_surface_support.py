"""Frozen nominal geometry diagnostic, not terrain correction or model selection."""
import argparse
from collections import Counter
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import zipfile

PIN=(18694,"5b3d3eefcd51597d212bec9d052728fe99a6539d4fd759d2790661919ceff827")
GRIDS=("001","0025")
SCENARIOS=(0,5,10,20,50)

def band(h):
    if not math.isfinite(h):raise ValueError("nonfinite nominal height")
    if h<0:return "BELOW_MODEL_TERRAIN"
    if h<2:return "0_TO_2"
    if h<10:return "2_TO_10"
    if h<=625:return "10_TO_625"
    return "ABOVE_625"

def classify(h,offset):
    if not math.isfinite(h) or not math.isfinite(offset) or offset<0:raise ValueError("invalid scenario")
    return 10+offset<=h<=625-offset

def audit(d):
    if d["schema"]!="geo05-native-profile-support/1" or d["absolute_datum_verified"] is not False or d["operational"] or d["candidate_count"]!=672:
        raise ValueError("original contract")
    rows=d["rows"]
    if len(rows)!=672 or len({r["osm_id"] for r in rows})!=672 or Counter(r["site"] for r in rows)!={"ax":141,"baqueira":531}:
        raise ValueError("candidate roster")
    results={}
    for site in ("ax","baqueira","all"):
        rr=[r for r in rows if site=="all" or r["site"]==site]
        counts=Counter();scenarios={str(x):Counter() for x in SCENARIOS}
        for r in rr:
            if set(r["grids"])!=set(GRIDS) or any(r["grids"][g]["state"]!="UNKNOWN" for g in GRIDS):raise ValueError("original eligibility")
            h=[r["grids"][g]["nominal_dsm_minus_model_m"] for g in GRIDS]
            counts[band(h[0])+"|"+band(h[1])]+=1
            for x in SCENARIOS:
                a,b=(classify(v,x) for v in h)
                scenarios[str(x)]["BOTH" if a and b else "ONLY_001" if a else "ONLY_0025" if b else "NEITHER"]+=1
        results[site]={"candidates":len(rr),"cross_table_001_then_0025":dict(counts),
            "hypothetical_symmetric_offset_m":{k:{j:v[j] for j in ("BOTH","ONLY_001","ONLY_0025","NEITHER")} for k,v in scenarios.items()},
            "below_0025_supported_001_nominal":counts["10_TO_625|BELOW_MODEL_TERRAIN"],
            "below_both_nominal":counts["BELOW_MODEL_TERRAIN|BELOW_MODEL_TERRAIN"]}
    return {"schema":"geo05-multiresolution-surface-support/1","original_sha256":PIN[1],
            "results":results,"datum_verified":False,"profile_availability_verified":False,
            "thermodynamic_values_generated":0,"operational":False,
            "note":"DSM minus grid terrain, hypothetical offsets not datum error estimates; no interpolation, below-terrain extrapolation, or automatic choice of resolution. Surface regimes and native 001 vertical support require independent evidence."}

def replay(path):
    b=path.read_bytes()
    if (len(b),sha256(b).hexdigest())!=PIN:raise ValueError("original identity")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        if z.namelist()!=["receipt.json"] or z.testzip() is not None:raise ValueError("archive roster")
        return audit(json.loads(z.read("receipt.json")))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--original",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=replay(a.original)
    with a.out.open("x",encoding="utf-8") as f:json.dump(d,f,sort_keys=True,allow_nan=False,indent=2);f.write("\n")
