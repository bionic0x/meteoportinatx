"""Native profile interpolation with explicit vertical-support and datum gates."""
import argparse
from collections import defaultdict,Counter
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import statistics
import zipfile
from alp_radiation_preserve import download_original

PIN=(17446379369,241530,"40cac8e940b4b06f4484833d6571dfa9209dc2cb12f1b56179aa5d43b630c242")
RECEIPT="cb5458b3d787d93a2e4eb8887bca843977e5213683287614fccf14417d9ea0fa"
LEVELS=(10,20,35,50,75,100,150,200,250,375,500,625,750,875,1000,1125,1250,1375,1500,1750,2000,2250,2500,2750,3000)
FIELDS=("t_c","native_tw_c","pressure_pa","rh_qc")
GAP=150.

def valid(r):
    return r is not None and r.get("pressure_support")=="NATIVE_LEVEL" and all(type(r.get(k)) in (int,float) and math.isfinite(r[k]) for k in FIELDS) and 55000<r["pressure_pa"]<110000 and 0<=r["rh_qc"]<=100 and r["native_tw_c"]<=r["t_c"]+.0001

def mix(x,y,h,lo,hi):
    if not valid(x) or not valid(y) or not lo<=h<=hi or not 0<hi-lo<=GAP or x["pressure_pa"]<=y["pressure_pa"]:return None
    a=(h-lo)/(hi-lo)
    v={k:(1-a)*x[k]+a*y[k] for k in FIELDS if k!="pressure_pa"}
    v["pressure_pa"]=math.exp((1-a)*math.log(x["pressure_pa"])+a*math.log(y["pressure_pa"]))
    return v

def at(column,h):
    if h in LEVELS:return {k:column[h][k] for k in FIELDS} if valid(column.get(h)) else None
    for lo,hi in zip(LEVELS,LEVELS[1:]):
        if lo<h<hi:return mix(column.get(lo),column.get(hi),h,lo,hi)
    return None

def site_envelope(column,terrain_m,target_m,offset_m,datum_verified=False):
    """Absolute heights must be demonstrably in the same vertical reference."""
    if datum_verified is not True:return {"state":"UNKNOWN","reason":"DATUM_NOT_VERIFIED"}
    if not all(type(v) in (int,float) and math.isfinite(v) for v in (terrain_m,target_m,offset_m)) or offset_m<0:return {"state":"UNKNOWN","reason":"INVALID_HEIGHT"}
    h=target_m-terrain_m;lo,hi=h-offset_m,h+offset_m
    # Entire uncertainty interval, including every knot and intervening segment.
    knots=sorted({lo,hi,h,*[x for x in LEVELS if lo<x<hi]})
    probes=sorted(set(knots+[(a+b)/2 for a,b in zip(knots,knots[1:])]))
    rows=[at(column,x) for x in probes]
    if any(r is None for r in rows):return {"state":"UNKNOWN","reason":"NO_COMPLETE_NATIVE_BRACKET"}
    env={k:[min(r[k] for r in rows),max(r[k] for r in rows)] for k in FIELDS}
    return {"state":"CONDITIONAL_INTERPOLATION","target_agl_m":h,"envelope":env,
            "thresholds":{str(t):"ELIGIBLE" if env["native_tw_c"][1]<=t else "INELIGIBLE" if env["native_tw_c"][0]>t else "UNKNOWN" for t in (-2.,-4.)},
            "wind_verified":False,"calibrated":False,"operational":False}

def replay():
    aid,n,h=PIN;b=download_original(aid)
    if len(b)!=n or sha256(b).hexdigest()!=h:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        if z.testzip() is not None or z.namelist()!=["receipt.json"]:raise ValueError("archive CRC")
        r=z.read("receipt.json")
    if sha256(r).hexdigest()!=RECEIPT:raise ValueError("receipt identity")
    d=json.loads(r)
    if d["pressure_levels"]!=25 or d["pressure_monotonic_columns"]!=143 or d["calibrated"] or d["scientific_skill_verified"]:raise ValueError("source support")
    columns=defaultdict(dict)
    for r in d["records"]:
        if r["pressure_support"]!="NATIVE_LEVEL":continue
        c=tuple(r["cell"]);z=r["height_agl_m"]
        if r["grid"]!="0025" or z not in LEVELS or z in columns[c]:raise ValueError("native identity")
        columns[c][z]=r
    if len(columns)!=143:raise ValueError("columns")
    errors=defaultdict(list);counts=Counter();classes={str(t):Counter() for t in (-2.,-4.)}
    for c in columns.values():
        for lo,mid,hi in zip(LEVELS,LEVELS[1:],LEVELS[2:]):
            if hi-lo>GAP:continue
            counts["expected"]+=1
            r=mix(c.get(lo),c.get(hi),mid,lo,hi);truth=c.get(mid)
            if r is None or not valid(truth):counts["missing"]+=1;continue
            counts["matched"]+=1
            for k in FIELDS:errors[k].append(r[k]-truth[k])
            for t in (-2.,-4.):
                a,b=r["native_tw_c"]<=t,truth["native_tw_c"]<=t
                classes[str(t)]["agree" if a==b else "false_eligible" if a else "false_ineligible"]+=1
    return {"schema":"subgrid-thermodynamic-profile/1","source_artifact":aid,"cycle":d["cycle"],"support":dict(counts),
            "metrics":{k:{"mae":statistics.mean(map(abs,v)),"bias":statistics.mean(v),"max_abs":max(map(abs,v))} for k,v in errors.items()},
            "thresholds":classes,"vertical_reference":"native AGL only","absolute_datum_verified":False,"geographic_candidates_adjusted":0,"calibrated":False,"scientific_skill_verified":False,"operational":False,
            "note":"Leave-one-native-level-out within one model cycle and grid. Not independent observations or validation of absolute-height terrain correction. No extrapolation."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    d=replay();a.out.write_text(json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n")
    print(json.dumps(d,sort_keys=True))
