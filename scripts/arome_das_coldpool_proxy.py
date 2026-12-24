"""Separate model vertical inversion from terrain-normalized station contrast."""
import argparse
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import zipfile

from alp_xema import STATIONS
from alp_xema_station_profile import observed_hourly_temperature
from alp_radiation_preserve import download_original

CYCLE="2026-12-20T12:00:00Z"
HOURLY=(17448403522,5617,"94d033b4bc8af483b161753e2014740878295f2d080e0a9cf47640f7febcff3c","28ef164e97e62bb1e5ec29df5ce907aa4c5adb941febf8c38af71877bf38cb75")
TERRAIN=(17445363604,1224,"62faad46488a1c38797099459542fdd420e56f5e71c4800a89d90b0db818996f","28f82831f7b9067bdbebeaea7f44ad139a1491f92f626053ca44dde5b9997e39")
REFERENCES=("Z3","Z9")
GRADIENT=.0065
HOUR=timedelta(hours=1)
UTC=timezone.utc

def finite(v):return type(v) in (float,int) and math.isfinite(v)

def contrast(valley,upper,z_valley,z_upper):
    if not all(finite(v) for v in (valley,upper,z_valley,z_upper)) or z_upper<=z_valley:return None
    return valley-upper-GRADIENT*(z_upper-z_valley)

def sign_state(values):
    if len(values)!=2 or not all(finite(v) for v in values):return "UNKNOWN"
    if all(v<0 for v in values):return "NEGATIVE_BOTH"
    if all(v>=0 for v in values):return "NONNEGATIVE_BOTH"
    return "MIXED"

def load(pin):
    aid,size,h,rh=pin;raw=download_original(aid)
    if len(raw)!=size or sha256(raw).hexdigest()!=h:raise ValueError("ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or z.namelist()!=["receipt.json"]:raise ValueError("CRC/roster")
        b=z.read("receipt.json")
    if sha256(b).hexdigest()!=rh:raise ValueError("receipt identity")
    d=json.loads(b)
    if d["cycle"]!=CYCLE or d["calibrated"] is not False or d["scientific_skill_verified"] is not False:raise ValueError("source contract")
    return d

def evaluate(hourly,terrain,obs,metadata,asof):
    if asof.utcoffset()!=timedelta(0):raise ValueError("UTC required")
    if hourly["schema"]!="arome-wcs-hourly-inversion/1" or terrain["schema"]!="arome-wcs-qc-reconciliation/1":raise ValueError("schema")
    t={(r["grid"],r["station"],r["lead_h"]):r for r in hourly["stations"]}
    z={(r["grid"],r["station"]):r for r in terrain["stations"]}
    if len(t)!=56 or len(z)!=8 or len(hourly["stations"])!=56 or len(terrain["stations"])!=8:raise ValueError("roster")
    for g in ("001","0025"):
        for s in ("DP",*REFERENCES):
            for l in range(7):
                if t[g,s,l]["cell"]!=z[g,s]["cell"] or not finite(t[g,s,l]["t_c"]):raise ValueError("cell or value")
            if z[g,s]["station_elevation_m"]!=STATIONS[s]["elevation_m"]:raise ValueError("station identity")
    start=datetime.fromisoformat(CYCLE.replace("Z","+00:00"));end=start+6*HOUR
    instants=[]
    for g in ("001","0025"):
        for l in range(7):
            vals={s:contrast(t[g,"DP",l]["t_c"],t[g,s,l]["t_c"],z[g,"DP"]["terrain_wcs_m"],z[g,s]["terrain_wcs_m"]) for s in REFERENCES}
            instants.append({"grid":g,"lead_h":l,"residual_c":vals,"contrast_state":sign_state(list(vals.values())),
                             "native_0025_vertical_inversion_state":t["0025","DP",l]["inversion"]["state"] if g=="0025" else None})
    observed={}
    if obs is not None:
        for s in ("DP",*REFERENCES):
            observed[s]=observed_hourly_temperature(obs,metadata,s,start,end,asof)
    windows=[]
    for g in ("001","0025"):
        for l in range(6):
            a=start+l*HOUR;b=a+HOUR
            means={s:sum(t[g,s,i]["t_c"] for i in (l,l+1))/2 for s in ("DP",*REFERENCES)}
            m={s:contrast(means["DP"],means[s],z[g,"DP"]["terrain_wcs_m"],z[g,s]["terrain_wcs_m"]) for s in REFERENCES}
            o={s:None for s in REFERENCES}
            mature=asof>=b+48*HOUR
            valid=mature and bool(observed) and all(observed[s][l]["state"]=="VALID" for s in ("DP",*REFERENCES))
            if valid:
                o={s:contrast(observed["DP"][l]["temperature_mean_c"],observed[s][l]["temperature_mean_c"],STATIONS["DP"]["elevation_m"],STATIONS[s]["elevation_m"]) for s in REFERENCES}
            windows.append({"grid":g,"start_h":l,"valid_from_utc":a.isoformat(),"valid_to_utc":b.isoformat(),
                            "matures_no_earlier_than_utc":(b+48*HOUR).isoformat(),"model_residual_c":m,
                            "observed_residual_c":o,"model_state":sign_state(list(m.values())),
                            "observed_state":sign_state(list(o.values())),"comparison_state":"COMMON" if valid else "NOT_MATURE" if not mature else "UNKNOWN_OBSERVATION",
                            "vertical_inversion_observed":None})
    return {"schema":"arome-das-coldpool-proxy/1","cycle":CYCLE,"asof_utc":asof.isoformat(),"gradient_k_per_km":6.5,
            "instants":instants,"windows":windows,"common_grid_hours":sum(r["comparison_state"]=="COMMON" for r in windows),
            "vertical_inversion_instrumentally_verified":False,"cold_pool_verified":False,"calibrated":False,"ledger_eligible":False,
            "note":"Negative residual is colder than the fixed-gradient interstation contrast, not a direct vertical inversion. Model uses its own native terrain, observations use declared station terrain. Two mountain references are separated horizontally and not a vertical sounding. Hour means use instantaneous endpoint trapezoid. No wind/stability evidence, no prospective skill."}

def checked(path,h):
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=h:raise ValueError("input identity")
    return json.loads(raw)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--asof",required=True)
    p.add_argument("--obs",type=Path);p.add_argument("--obs-sha");p.add_argument("--meta",type=Path);p.add_argument("--meta-sha")
    a=p.parse_args();opts=(a.obs,a.obs_sha,a.meta,a.meta_sha)
    if any(opts) and not all(opts):raise ValueError("all observation pins required")
    at=datetime.fromisoformat(a.asof.replace("Z","+00:00"))
    if at>datetime.now(UTC):raise ValueError("future cutoff")
    d=evaluate(load(HOURLY),load(TERRAIN),checked(a.obs,a.obs_sha) if a.obs else None,checked(a.meta,a.meta_sha) if a.meta else None,at)
    d.update({"observations_sha256":a.obs_sha,"metadata_sha256":a.meta_sha})
    a.out.mkdir(parents=True,exist_ok=False)
    raw=json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n";(a.out/"receipt.json").write_text(raw)
    print(json.dumps({"instants":d["instants"],"common_grid_hours":d["common_grid_hours"],"receipt_sha256":sha256(raw.encode()).hexdigest()}))
