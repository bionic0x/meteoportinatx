#!/usr/bin/env python3
"""Preregister candidate station/forecast windows before their validity begins.

No observation scores, no automatic admission, no change to the original forecast.
"""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import regional_grid_sma_06utc as align

MODEL="dwd_icon_eu_eps"
TERRAIN_RUN=50498433224
ALIGN_RUN=50497583891
ALIGNED_SHA="1403dad5762664e58813b83aad3162096c99876795525c8e22c1bdae5712c54d"
STATION_IDS={"Coll Ordino":"99130022","Bony de les Neres":"99130012"}

def sha(b):return hashlib.sha256(b).hexdigest()

def compile_plan(t,a,now):
    if t["schema"]!="regional-sma-terrain-audit/1" or a["schema"]!="regional-sma-06utc-freeze/1":
        raise ValueError("unexpected source schema")
    if not align.stamp(a["frozen_at"])<=align.stamp(t["frozen_at"])<=now<align.START:
        raise ValueError("preregistration deadline or source ordering")
    if t["admitted_stations"] or t["paired_observations"] or t["calibrated"]:
        raise ValueError("unexpected admitted samples")
    ix={}
    for rec in a["records"]:
        r=dict(rec);h=r.pop("record_sha256")
        if align.identity(r)!=h or h in ix:raise ValueError("invalid aligned record identity")
        ix[h]=r
    rows=[]
    for label,s in t["stations"].items():
        for model,x in s["models"].items():
            if x["state"]!="SPATIOTEMPORAL_CANDIDATE":continue
            if model!=MODEL or STATION_IDS.get(label)!=s["station_id"]:
                raise ValueError("candidate set changed")
            g=x["geometry"];b=x["barrier"]
            if g["state"]!="GEOMETRIC_CANDIDATE" or b["state"]!="BARRIER_SCREEN_PASSED":
                raise ValueError("screening inconsistency")
            if x["eligible_for_scoring"] or x["complete_windows"]!=3:raise ValueError("unexpected admission or coverage")
            for w in x["windows"]:
                f=ix[w["forecast_sha256"]]
                if f["model"]!=model or f["native_location"]!=g["native_location"] or f["valid_from"]!=w["valid_from"] or f["valid_to"]!=w["valid_to"]:
                    raise ValueError("window mismatch")
                if len(f["members"])!=40:raise ValueError("incomplete ICON ensemble")
                if any(type(v) not in (int,float) or not __import__("math").isfinite(v) or v<0 for v in f["members"].values()):
                    raise ValueError("invalid member value")
                row={"station_id":s["station_id"],"station_label":label,"station_location":s["location"],
                     "model":model,"native_location":f["native_location"],"forecast_sha256":w["forecast_sha256"],
                     "valid_from":w["valid_from"],"valid_to":w["valid_to"],"unit":"cm",
                     "target":"provider_accumulated_snowfall","members":f["members"],
                     "quantiles":f["quantiles"],"observation_target":"observed_new_snowfall",
                     "geometry":g,"barrier":b,"admission_state":"CANDIDATE_ONLY"}
                row["candidate_sha256"]=align.identity(row);rows.append(row)
    expected={(sid,start.isoformat(),end.isoformat()) for sid in STATION_IDS.values() for start,end in align.PERIODS}
    actual={(r["station_id"],r["valid_from"],r["valid_to"]) for r in rows}
    if actual!=expected or len(rows)!=6:raise ValueError("candidate roster mismatch")
    nodes={tuple(r["native_location"]) for r in rows}
    if len(nodes)!=2:raise ValueError("unexpected native node roster")
    return {"schema":"regional-sma-verification-plan/1","registered_at":now.isoformat(),
            "terrain_run":TERRAIN_RUN,"alignment_run":ALIGN_RUN,"candidates":rows,
            "distinct_native_nodes":len(nodes),"admitted_observations":0,"calibrated":False,
            "observation_admission":{"require_exact_utc_window":True,"require_station_identity":True,
                "require_documented_measurement_method":True,"require_documented_qc":True,
                "require_source_receipt_sha256":True,"require_available_at_after_window":True,
                "missing_is_zero":False,"no_forecast_replacement":True,
                "no_threshold_change_after_observation":True},
            "metrics_if_admitted":{"crps":"empirical ensemble CRPS","brier_thresholds_cm":[1,5,10,20],
                 "point_forecast":"ensemble median","errors":["MAE","RMSE","bias"],
                 "interval":"P10-P90 coverage","minimum_samples_for_skill_claim":None},
            "note":"Two stations and three windows are one event, not six independent samples. No cross-family skill comparison: ECMWF and GEFS rejected at all nine stations. No skill or calibration claim based on this event alone."}

def selftest():
    try:compile_plan({"schema":"bad"},{"schema":"bad"},align.START)
    except ValueError:pass
    else:raise AssertionError("invalid source admitted")
    assert len({(sid,a.isoformat(),b.isoformat()) for sid in STATION_IDS.values() for a,b in align.PERIODS})==6
    print("SMA preregistration selftest OK")

def main(tdir,adir,out):
    tr=(tdir/"manifest.json").read_bytes();ar=(adir/"manifest.json").read_bytes()
    t=json.loads(tr);a=json.loads(ar)
    if sha(ar)!=ALIGNED_SHA or t["aligned_manifest_sha256"]!=ALIGNED_SHA:
        raise ValueError("alignment source digest mismatch")
    sr=(tdir/"spatial/manifest.json").read_bytes()
    if sha(sr)!=t["spatial_manifest_sha256"]:raise ValueError("spatial manifest digest mismatch")
    plan=compile_plan(t,a,dt.datetime.now(dt.timezone.utc))
    plan.update(terrain_manifest_sha256=sha(tr),alignment_manifest_sha256=sha(ar),spatial_manifest_sha256=sha(sr))
    out.mkdir(parents=True,exist_ok=False)
    raw=(json.dumps(plan,ensure_ascii=False,allow_nan=False)+"\n").encode()
    (out/"manifest.json").write_bytes(raw)
    print(json.dumps({**plan,"candidates":[{k:v for k,v in r.items() if k not in ("members","geometry","barrier")} for r in plan["candidates"]],
        "manifest_sha256":sha(raw)},ensure_ascii=False,allow_nan=False))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--terrain",type=Path,default=Path("terrain"))
    p.add_argument("--aligned",type=Path,default=Path("aligned"))
    p.add_argument("--out",type=Path,default=Path("regional-sma-verification-plan"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:main(a.terrain,a.aligned,a.out)
