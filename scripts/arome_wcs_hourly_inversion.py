"""Frozen seven-hour temperature profiles and two-endpoint thermal screen."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path

from arome_wcs_profile_qc import frozen
from arome_wcs_qc_reconcile import CYCLE,STATIONS,coverage_url,decode,pinned,qc

HOURLY=(17448725825,65718,"617491246c10c38d331ac918819f88eee28468b75e572e597f890db7d6c5de03","be7d00fd987d724d89773da5d5b4464bc36b1d6536914474eba1b560da0ff097")
PROFILE=(17446193783,42833,"d996abcd73e1ad37421fd0dd7a862fbc2dee055f2e4edbcb1d96ec787383c0fa","f304ee61ac53b44bc1b98c2fcdf122ddc23413f49229c05feed1973514eb7441")
LEVELS=(2,10,20,35,50,75,100,150)
THRESHOLDS=(-2.,-4.)

def inversions(temperatures,steps):
    if len(temperatures)!=len(LEVELS) or len(steps)!=len(LEVELS) or not all(type(v) in (float,int) and math.isfinite(v) for v in temperatures+steps) or min(steps)<=0:
        return {"state":"UNKNOWN","layers":[]}
    layers=[];start=None
    for i in range(len(LEVELS)-1):
        up=temperatures[i+1]-temperatures[i]>(steps[i+1]+steps[i])/2+1e-4
        if up and start is None:start=i
        if start is not None and (not up or i==len(LEVELS)-2):
            end=i+1 if up else i
            rise=temperatures[end]-temperatures[start]
            if rise>=.2:layers.append({"base_agl_m":LEVELS[start],"top_agl_m":LEVELS[end],"rise_c":rise,"gradient_c_per_100m":100*rise/(LEVELS[end]-LEVELS[start])})
            start=None
    return {"state":"INVERSION" if layers else "NO_DETECTED_INVERSION","layers":layers}

def window(a,b,threshold):
    if a is None or b is None:return "UNKNOWN"
    return "SAMPLED_ELIGIBLE" if max(a,b)<=threshold else "SAMPLED_INELIGIBLE"

def replay():
    fields={}
    z,d=pinned(17443414391)
    with z:
        for r in d["rows"]:
            if r["field"]=="terrain":continue
            k=(r["grid"],r["field"],2,0)
            fields[k]=decode(z.read(r["file"]),*k)
    z,d=frozen(PROFILE)
    with z:
        for r in d["rows"]:
            if r["field"]=="t2" and r["height_m"] in LEVELS:
                k=(r["grid"],r["field"],r["height_m"],0)
                fields[k]=decode(z.read(r["file"]),*k)
    z,d=frozen(HOURLY)
    with z:
        if d["captured"]!=78 or len(d["rows"])!=78:raise ValueError("hourly roster")
        for r in d["rows"]:
            k=(r["grid"],r["field"],r["height_m"],r["lead_h"])
            if k in fields or r["url"]!=coverage_url(*k):raise ValueError("hourly request identity")
            fields[k]=decode(z.read(r["file"]),*k)
    expected={(g,f,2,l) for g in ("001","0025") for f in ("t2","tw2","rh2") for l in range(7)}|{("0025","t2",h,l) for h in LEVELS[1:] for l in range(7)}
    if set(fields)!=expected:raise ValueError("hourly field roster")
    stations=[];windows=[]
    for g in ("001","0025"):
        coords=fields[g,"t2",2,0]["coords"]
        if any(v["coords"]!=coords for k,v in fields.items() if k[0]==g):raise ValueError("same cells")
        for sid,st in sorted(STATIONS.items()):
            i=min(range(len(coords)),key=lambda i:(coords[i][0]-st["lat"])**2+((coords[i][1]-st["lon"])*math.cos(math.radians(st["lat"])))**2)
            records=[]
            for l in range(7):
                t,tw,rh=[fields[g,f,2,l] for f in ("t2","tw2","rh2")]
                a,b,c=[x["values"][i] for x in (t,tw,rh)]
                q=qc(a,b,c,t["packing_step"],tw["packing_step"],rh["packing_step"])
                row={"grid":g,"station":sid,"lead_h":l,"cell":coords[i],"t_c":a-273.15,"tw_c":b-273.15,"rh_raw":c,"qc":q}
                if g=="0025":
                    p=[fields[g,"t2",h,l] for h in LEVELS]
                    temp=[x["values"][i]-273.15 for x in p]
                    row.update({"levels_agl_m":LEVELS,"temperature_profile_c":temp,"inversion":inversions(temp,[x["packing_step"] for x in p])})
                records.append(row);stations.append(row)
            for x,y in zip(records,records[1:]):
                a,b=[r["qc"]["tw_qc_k"]-273.15 if r["qc"]["state"]=="VALID" else None for r in (x,y)]
                windows.append({"grid":g,"station":sid,"start_h":x["lead_h"],"end_h":y["lead_h"],"thermal":{str(t):window(a,b,t) for t in THRESHOLDS}})
    return {"schema":"arome-wcs-hourly-inversion/1","cycle":CYCLE,"source_fields":len(fields),"stations":stations,"windows":windows,"vertical_temperature_levels":LEVELS,"inversion_min_rise_c":.2,"calibrated":False,"scientific_skill_verified":False,"note":"Instantaneous native 2m samples at seven leads and 0025 temperature only at 8 levels. No pressure/humidity profiles at all hours; no extrapolation, no continuous Tw or gun operation guarantee. Inversion is a sampled temperature rise, not diagnosed cold-air pooling."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    d=replay();a.out.mkdir(parents=True,exist_ok=False)
    raw=json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n";(a.out/"receipt.json").write_text(raw)
    print(json.dumps({"source_fields":d["source_fields"],"inversions":[r for r in d["stations"] if r.get("inversion",{}).get("state")=="INVERSION"],"windows":d["windows"],"receipt_sha256":sha256(raw.encode()).hexdigest()}))
