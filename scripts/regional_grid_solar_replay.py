#!/usr/bin/env python3
"""Replay archived terrain radiation with explicit rejection causes and native-node geometry."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import regional_grid_terrain_solar as solar
import regional_grid_5d as grid
import regional_grid_slr as slr
import regional_grid_phase as phase

def old_reason(ghi,beam,diff,geo,site):
    if not all(grid.finite(v) and 0<=v<=1500 for v in (ghi,beam,diff)):
        return "INVALID_COMPONENT"
    if abs(ghi-beam-diff)>max(3.,.03*ghi):
        return "COMPONENT_CLOSURE"
    if ghi==beam==diff==0:return None
    h,t,s=geo
    if h<=0:return "GEOMETRIC_NIGHT"
    if beam>0 and h<.05:return "LOW_SUN_GUARD"
    if beam>0 and beam/h>1415:return "BEAM_CEILING"
    if solar.project(ghi,beam,diff,geo,site) is None:return "OTHER_GEOMETRY"
    return None

revised=solar.project_native
EXPECTED_SITES={site for sites in solar.NODES.values() for site in sites}
REPLAY_HOURS=72


def acceptance(report):
    """Fixed support contract for this archived 72h ensemble replay.

    A populated report, successful transport, or partial site cannot pass.
    Counts are checked against the design, not against the available rows.
    """
    sites=report.get("sites",{})
    missing=sorted(EXPECTED_SITES-set(sites))
    unexpected=sorted(set(sites)-EXPECTED_SITES)
    expected=phase.N*REPLAY_HOURS
    rejected=[]
    for site in sorted(EXPECTED_SITES & set(sites)):
        row=sites[site]
        if (row.get("state")!="COMPLETE"
                or row.get("revised_complete_members")!=phase.N
                or row.get("valid_hours")!=expected
                or row.get("expected_hours")!=expected
                or row.get("revised_rejection_hours")!={}):
            rejected.append(site)
    try:
        start,end=map(dt.datetime.fromisoformat,report["period"])
        period_ok=(start.utcoffset()==dt.timedelta(0)
                   and end.utcoffset()==dt.timedelta(0)
                   and start.minute==start.second==start.microsecond==0
                   and end-start==dt.timedelta(hours=REPLAY_HOURS))
    except (KeyError,TypeError,ValueError):
        period_ok=False
    return {"state":"PASS" if period_ok and not (missing or unexpected or rejected) else "FAIL",
            "expected_sites":len(EXPECTED_SITES),"expected_members_per_site":phase.N,
            "expected_hours_per_member":REPLAY_HOURS,
            "expected_member_hours":len(EXPECTED_SITES)*expected,
            "missing_sites":missing,"unexpected_sites":unexpected,
            "rejected_sites":rejected,"period_ok":period_ok,
            "scientific_skill_verified":False}

def audit(ts,data,loc,site,start,end):
    ix={t:i for i,t in enumerate(ts)}
    if len(ix)!=len(ts):
        return {"state":"UNKNOWN","reason":"duplicate interval labels"}
    dates=[start+dt.timedelta(hours=i) for i in range(1,int((end-start).total_seconds()/3600)+1)]
    if any(t.strftime("%Y-%m-%dT%H:%M") not in ix for t in dates):
        return {"state":"UNKNOWN","reason":"missing interval"}
    geometries=[solar.shaded_geometry(site["lat"],site["lon"],t,site["slope_deg"],site["aspect_deg"],site["horizon_deg"]) for t in dates]
    native=[solar.solar_geometry(loc[0],loc[1],t,0.,0.)[0] for t in dates]
    old=Counter();new=Counter();by_hour=Counter();examples={};rows=[];old_complete=0;paired=[]
    valid_hours=0;total_hours=0
    for mid in sorted(data["snowfall"],key=str):
        sums=[0.,0.,0.]; old_sums=[0.,0.,0.]; a_ok=b_ok=True
        for t,g,h in zip(dates,geometries,native):
            i=ix[t.strftime("%Y-%m-%dT%H:%M")]
            ghi,beam,diff=(data[k][mid][i] for k in ("shortwave_radiation","direct_radiation","diffuse_radiation"))
            total_hours+=1
            r=old_reason(ghi,beam,diff,g,site)
            if r:
                a_ok=False;old[r]+=1;by_hour[(r,t.hour)]+=1
                examples.setdefault(r,{"time_utc":t.isoformat(),"member":str(mid),"ghi":ghi,"beam":beam,"diffuse":diff,"native_h":h,"site_h":g[0]})
            else:
                p=solar.project(ghi,beam,diff,g,site)
                for j,v in enumerate((ghi,*p)):old_sums[j]+=v*.0036
            p,r=revised(ghi,beam,diff,h,g,site)
            if r:
                b_ok=False;new[r]+=1
                examples.setdefault("revised:"+r,{"time_utc":t.isoformat(),"member":str(mid),"ghi":ghi,"beam":beam,"diffuse":diff,"native_h":h,"site_h":g[0]})
            else:
                valid_hours+=1
                for j,v in enumerate((ghi,*p)):sums[j]+=v*.0036
        old_complete+=int(a_ok)
        if b_ok:rows.append(sums)
        if a_ok and b_ok:paired.append(sums[2]-old_sums[2])
    return {"state":"COMPLETE" if len(rows)==phase.N else "PARTIAL_OR_UNKNOWN",
        "old_complete_members":old_complete,"revised_complete_members":len(rows),
        "valid_hours":valid_hours,"expected_hours":total_hours,
        "old_rejection_hours":dict(old),"revised_rejection_hours":dict(new),
        "old_rejection_hours_utc":[{"reason":r,"hour":h,"count":v} for (r,h),v in sorted(by_hour.items())],
        "examples":examples,
        **{k:slr.residual.stats([r[j] for r in rows]) if len(rows)==phase.N else None for j,k in enumerate(("horizontal_mj_m2","tilted_unshaded_mj_m2","tilted_shaded_mj_m2"))},
        "paired_shade_loss_mj_m2":slr.residual.stats([r[1]-r[2] for r in rows]) if len(rows)==phase.N else None,
        "old_new_paired_shaded_difference":slr.residual.stats(paired) if paired else None}

def replay(src,out):
    raw_m=(src/"manifest.json").read_bytes();m=json.loads(raw_m)
    start,end=map(dt.datetime.fromisoformat,m["period"])
    report={"experimental":True,"source_manifest_sha256":hashlib.sha256(raw_m).hexdigest(),
        "period":m["period"],"sites":{},"note":"Native horizontal beam normalized by native solar geometry. Diffuse twilight allowed. Constant daylight DNI approximation; no terrain-reflected flux. Original data unchanged."}
    for path,sha in m["terrain_tile_sha256"].items():
        if hashlib.sha256((solar.ROOT/path).read_bytes()).hexdigest()!=sha:raise ValueError("terrain digest mismatch")
    for key,rec in m["nodes"].items():
        if not rec.get("file"):continue
        if Path(rec["file"]).name!=rec["file"]:raise ValueError("invalid path")
        raw=(src/rec["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=rec["sha256"]:raise ValueError("weather digest mismatch")
        row=json.loads(raw);loc=[row.get(k) for k in ("latitude","longitude","elevation")]
        if loc!=rec.get("location") or not all(grid.finite(v) for v in loc):raise ValueError("location mismatch")
        ts,data=slr.parse(row,solar.FIELDS)
        for sid,item in rec["sites"].items():
            if "terrain" in item:report["sites"][sid]={"location":loc,**audit(ts,data,loc,item["terrain"],start,end)}
    report["acceptance"]=acceptance(report)
    out.mkdir(parents=True,exist_ok=True)
    grid.write_json(out/"manifest.json",report)
    print(json.dumps({"sites":report["sites"],"acceptance":report["acceptance"],
                      "source_manifest_sha256":report["source_manifest_sha256"]},
                     ensure_ascii=False,allow_nan=False))
    return report["acceptance"]["state"]=="PASS"

def selftest():
    site={"slope_deg":0,"sky_view_horizontal":1}
    assert old_reason(2,1,1,(.02,.02,.02),site)=="LOW_SUN_GUARD"
    assert revised(2,1,1,.02,(.02,.02,.02),site)==((2.,2.),None)
    assert revised(2,0,2,0.,(0.,0.,0.),site)==((2.,2.),None)
    assert revised(2,1,1,0.,(0.,0.,0.),site)[1]=="BEAM_AT_NATIVE_NIGHT"
    assert revised(100,100,0,.01,(.01,.01,.01),site)[1]=="BEAM_CEILING"
    assert revised(100,10,10,.5,(.5,.5,.5),site)[1]=="COMPONENT_CLOSURE"
    print("terrain solar replay selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("solar"))
    p.add_argument("--out",type=Path,default=Path("regional-solar-replay"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if replay(a.source,a.out) else 2)
