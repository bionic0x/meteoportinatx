"""Strict retrospective hourly comparison for frozen M0/M1/M2-H/M2-HR."""
import argparse
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import zipfile

from arome_m2h import CYCLE, STATIONS
from arome_m2h_hp2_brackets import thermal_records
from arome_hp2_vertical_witness import read_sp2
from alp_xema_station_profile import observed_hourly_temperature
from alp_radiation_preserve import download_original

ARTIFACT=17441277408
ZIP_SHA="172ea9094ed8052d53ed84c3899fb0fcbf2fe16be6fce31421a139ebabac7958"
RECEIPT_SHA="3de087bfbf1fd1fe05889386be3520387b9b0fdc481822b2ef41adc0bc863ab4"
MODELS=("M0","M1","M2H","M2HR")
HOUR=timedelta(hours=1)
MATURITY=timedelta(hours=48)
STATION_IDS=("DP","Z3","Z9")
UTC=timezone.utc

def finite(v):return type(v) in (float,int) and math.isfinite(v)

def load_hr(download=download_original):
    raw=download(ARTIFACT)
    if len(raw)!=4214363 or sha256(raw).hexdigest()!=ZIP_SHA:raise ValueError("M2HR ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None:raise ValueError("CRC")
        b=z.read("receipt.json")
        if sha256(b).hexdigest()!=RECEIPT_SHA:raise ValueError("receipt identity")
        d=json.loads(b)
        if d["schema"]!="arome-m2hr-adjacent/1" or len(d["records"])!=28 or len(d["fields"])!=7 or d["calibrated"] is not False:raise ValueError("contract")
        for f in d["fields"]:
            raw=z.read(f["filename"])
            if len(raw)!=f["bytes"] or sha256(raw).hexdigest()!=f["sha256"]:raise ValueError("field identity")
    return d["records"]

def instants():
    _,points=read_sp2();thermal=thermal_records();hr=load_hr()
    h={(r["station"],r["lead"]):r for r in hr}
    if len(h)!=28:raise ValueError("HR roster")
    result={}
    for r in thermal:
        sid,l=r["station"],r["lead"]
        if sid not in STATION_IDS:continue
        row=h[sid,l];case=next((x for x in row["cases"] if x["offset_m"]==2),None)
        m0=r["m0_nearest_c"];ground=points[(sid,0,0)]["height_m"]
        m1=m0-.0065*(STATIONS[sid]["elevation_m"]-ground) if finite(m0) else None
        m2=r["m2h"]["temperature_c"] if r["m2h"]["state"]=="EXPERIMENTAL_CONDITIONAL" else None
        mhr=case["gp"]["temperature_c"] if case and case["state"]=="EXPERIMENTAL_ROBUST" else None
        if (sid,l) in result:raise ValueError("duplicate")
        result[sid,l]={"M0":m0,"M1":m1,"M2H":m2,"M2HR":mhr}
    if set(result)!={(s,l) for s in STATION_IDS for l in range(7)}:raise ValueError("thermal roster")
    return result

def errors(pairs):
    return {"n":len(pairs),"bias_c":sum(pairs)/len(pairs),"mae_c":sum(abs(x) for x in pairs)/len(pairs),"rmse_c":math.sqrt(sum(x*x for x in pairs)/len(pairs))} if pairs else {"n":0,"bias_c":None,"mae_c":None,"rmse_c":None}

def evaluate(samples,obs,meta,asof):
    if asof.utcoffset()!=timedelta(0):raise ValueError("UTC required")
    start=datetime.fromisoformat(CYCLE.replace("Z","+00:00"));end=start+6*HOUR
    rows=[]
    for sid in STATION_IDS:
        observations=observed_hourly_temperature(obs,meta,sid,start,end,asof) if obs is not None else None
        for l in range(6):
            a=start+l*HOUR;b=a+HOUR
            pred={k:(samples[sid,l][k]+samples[sid,l+1][k])/2 if all(finite(samples[sid,i][k]) for i in (l,l+1)) else None for k in MODELS}
            mature=asof>=b+MATURITY
            o=observations[l] if observations is not None else None
            value=o["temperature_mean_c"] if o and mature and o["state"]=="VALID" else None
            state="NOT_MATURE" if not mature else "UNKNOWN_OBSERVATION" if value is None else "UNKNOWN_MODEL_SUPPORT" if not all(finite(v) for v in pred.values()) else "COMMON"
            rows.append({"station":sid,"lead_from":l,"valid_from_utc":a.isoformat(),"valid_to_utc":b.isoformat(),"matures_no_earlier_than_utc":(b+MATURITY).isoformat(),"predicted_hour_mean_c":pred,"observed_c":value,"state":state})
    common=[r for r in rows if r["state"]=="COMMON"]
    return {"schema":"arome-m2hr-hourly-common-support/1","asof_utc":asof.isoformat(),"cycle":CYCLE,"rows":rows,
            "potential_common_hours":sum(all(finite(v) for v in r["predicted_hour_mean_c"].values()) for r in rows),"common_hours":len(common),
            "descriptive_errors":{k:errors([r["predicted_hour_mean_c"][k]-r["observed_c"] for r in common]) for k in MODELS},
            "calibrated":False,"ledger_eligible":False,"scientific_skill_verified":False,
            "note":"M0 nearest T2m, M1 fixed -6.5K/km nearest SP2 ground, M2H frozen nominal, M2HR central geopotential estimate only when both conventions support ±2m. Hour means approximated by trapezoid between instantaneous endpoints. Original forecast not independently prospective; descriptive errors only. ZD excluded from original XEMA three-station helper and remains unsupported under 300m gate."}

def checked(path,digest):
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=digest:raise ValueError("observation input identity")
    return json.loads(raw)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--asof",required=True);p.add_argument("--obs",type=Path);p.add_argument("--obs-sha");p.add_argument("--meta",type=Path);p.add_argument("--meta-sha")
    a=p.parse_args();opts=(a.obs,a.obs_sha,a.meta,a.meta_sha)
    if any(opts) and not all(opts):raise ValueError("observation and metadata pins required")
    asof=datetime.fromisoformat(a.asof.replace("Z","+00:00"))
    if asof>datetime.now(UTC):raise ValueError("future evaluation cutoff")
    d=evaluate(instants(),checked(a.obs,a.obs_sha) if a.obs else None,checked(a.meta,a.meta_sha) if a.meta else None,asof)
    d["observation_sha256"]=a.obs_sha;d["metadata_sha256"]=a.meta_sha
    a.out.mkdir(parents=True,exist_ok=False)
    raw=json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n";(a.out/"receipt.json").write_text(raw)
    print(json.dumps({k:d[k] for k in ("potential_common_hours","common_hours","descriptive_errors")}|{"receipt_sha256":sha256(raw.encode()).hexdigest()}))
