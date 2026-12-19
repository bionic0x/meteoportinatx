#!/usr/bin/env python3
"""Candidate geometric observability gates, retrospective diagnostic only.

Predictors use GLO-30, TCD, and nominal sensing time, not FSC codes/QAFLAGS.
The two dates already inspected are development data, not held-out validation.
"""
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re

from geo_obs_e1b_raster_probe import canonical, safe_error, sha
from geo_obs_fsc_tcd_join import run as joint_run
from geo_obs_terrain import Terrain, PINS, solar, normal_incidence, ray_horizons, classify

STATES=("SELF_SHADOW","CAST_SHADOW","ILLUMINATED","MARGINAL","UNKNOWN","NIGHT")
DENSITY=(("open",0,10),("mixed",10,40),("forested",40,90),("dense",90,101))
BATCH=2048

def summarize(arr,w,tcd,states):
    import numpy as np
    # Candidate masks depend exclusively on pre-acquisition predictors.
    known=np.isfinite(tcd["mean"])&np.isfinite(tcd["range"])
    open_=known&(tcd["mean"]<10)
    low=known&(tcd["range"]<40)
    lit=states=="ILLUMINATED"
    shadow=(states=="SELF_SHADOW")|(states=="CAST_SHADOW")
    gates={"all_domain":np.ones(w.shape,dtype=bool),
           "illuminated":lit,
           "illuminated_or_marginal":lit|(states=="MARGINAL"),
           "illuminated_open":lit&open_,
           "illuminated_open_low_range":lit&open_&low}
    if not set(np.unique(states)).issubset(STATES):
        raise ValueError("unexpected terrain state")
    if np.any(~np.isfinite(w)) or np.any(w<=0):
        raise ValueError("invalid domain weights")
    og,toc,qo,qt,flags=(arr[k] for k in ("snow_ground","snow_canopy","ground_quality","canopy_quality","quality_flags"))
    joint=(og<=100)&(toc<=100)&(qo<=3)&(qt<=3)
    strict=joint&(qo<=1)&(qt<=1)
    fv=flags<=31;fs=fv&((flags&1)!=0)
    def area(mask):
        return float(w[mask].sum())
    def pct(a,b):
        return 100*a/b if b else None
    total=float(w.sum());valid=area(joint);positive=area(strict)
    def measure(m):
        a=area(m);j=area(m&joint);st=area(m&strict)
        return {"area_m2":a,"domain_fraction_pct":pct(a,total),"qa03_area_m2":j,"qa01_area_m2":st,
                "qa01_full_candidate_pct":pct(st,a),"qa_survival_pct":pct(st,j),
                "qa01_recall_pct":pct(st,positive),"qa01_excluded_area_m2":max(0.,positive-st),
                "qa03_recall_pct":pct(j,valid),"flag_known_area_m2":area(m&fv),
                "hillshade_flag_area_m2":area(m&fs)}
    rows=[]
    for state in STATES:
        for label,lo,hi in (*DENSITY,("unknown",None,None)):
            density=~known if lo is None else known&(tcd["mean"]>=lo)&(tcd["mean"]<hi)
            for name,hetero in (("range_lt40",low),("range_ge40",known&(~low)),("range_unknown",~known)):
                mask=(states==state)&density&hetero
                if area(mask)>0:
                    rows.append({"terrain":state,"tcd_stratum":label,"heterogeneity":name,**measure(mask)})
    for key,target in (("area_m2",total),("qa03_area_m2",valid),("qa01_area_m2",positive)):
        if not math.isclose(sum(row[key] for row in rows),target,rel_tol=1e-8,abs_tol=1e-4):
            raise ValueError("area partition failed")
    return {"domain_area_m2":total,"qa03_area_m2":valid,"qa01_area_m2":positive,
            "definite_shadow":measure(shadow),"strata":rows,
            "gates":{name:measure(mask) for name,mask in gates.items()},
            "ledger_eligible":False}

def diagnostic(dem,sample,tf,rr,cc,arr,w,tcd):
    import numpy as np
    from pyproj import Transformer
    match=re.fullmatch(r"CLMS_WSI_FSC_020m_T31T[A-Z]{2}_(\d{8}T\d{6})_S2[A-D]_V200",sample["name"])
    if match is None:
        raise ValueError("unknown nominal sensing time")
    t=datetime.strptime(match.group(1),"%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
    if t.date().isoformat()!=sample["date"]:
        raise ValueError("nominal date mismatch")
    x=tf.c+(cc+.5)*20;y=tf.f-(rr+.5)*20
    lon,lat=Transformer.from_crs(32631,4326,always_xy=True).transform(x,y)
    e,n,u,az,el=solar(t,lat,lon)
    z,gx,gy=dem.slopes(lon,lat)
    incidence=normal_incidence(gx,gy,e,n,u)
    h={5000:[],10000:[]}
    for i in range(0,len(rr),BATCH):
        sl=slice(i,i+BATCH)
        result=ray_horizons(dem,lon[sl],lat[sl],az[sl],z[sl])
        for r in h:
            h[r].append(result[r])
    states={r:classify(incidence,el,np.concatenate(v)) for r,v in h.items()}
    return {"schema":"geo-obs-observability-development/0.1",
            "nominal_sensing_utc":t.isoformat(),"dem_sha256":PINS,
            "radii":{str(r):summarize(arr,w,tcd,st) for r,st in states.items()},
            "radius_class_change_area_m2":float(w[states[5000]!=states[10000]].sum()),
            "validation_class":"RETROSPECTIVE_DEVELOPMENT_ONLY",
            "predictor_inputs":["TCD_2024","TCD_range","GLO30","nominal_sensing_utc"],
            "outcome_only":["FSCOG","FSCTOC","FSCOG-QA","FSCTOC-QA","QAFLAGS"],
            "note":"No forecast cloud predictor, no independent physical validation, no probability calibration.",
            "ledger_eligible":False}

def self_test():
    import numpy as np
    arr={k:np.array(v,dtype=np.uint8) for k,v in {
        "snow_ground":[80,80,80,255],"snow_canopy":[70,70,70,255],
        "ground_quality":[0,3,1,255],"canopy_quality":[1,3,0,255],
        "quality_flags":[0,1,0,255]}.items()}
    w=np.array([100.,200.,300.,400.])
    tcd={"mean":np.array([5.,5.,50.,np.nan]),"range":np.array([0.,80.,0.,np.nan])}
    states=np.array(["ILLUMINATED","SELF_SHADOW","ILLUMINATED","UNKNOWN"])
    a=summarize(arr,w,tcd,states)
    g=a["gates"]["illuminated_open_low_range"]
    assert g["area_m2"]==100 and g["qa01_recall_pct"]==25
    assert a["gates"]["illuminated"]["qa01_full_candidate_pct"]==100
    assert a["definite_shadow"]["qa01_area_m2"]==0
    # Outcome changes must not change the geometric candidate support.
    arr["quality_flags"][:]=255;arr["ground_quality"][:]=255
    b=summarize(arr,w,tcd,states)
    assert all(b["gates"][k]["area_m2"]==v["area_m2"] for k,v in a["gates"].items())
    assert b["gates"]["illuminated"]["qa_survival_pct"] is None
    print("Observability candidate independence and area tests PASS")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    for name in ("fsc","tcd","dem","out"):
        p.add_argument("--"+name,type=Path)
    p.add_argument("--site");p.add_argument("--date");a=p.parse_args()
    if a.self_test:
        self_test();return 0
    if not all((a.fsc,a.tcd,a.dem,a.out,a.site,a.date)):
        p.error("fixed manifests, dem, site, date, out required")
    f=a.fsc.read_bytes();t=a.tcd.read_bytes()
    try:
        dem=Terrain(a.dem)
        def extra(*args):
            return diagnostic(dem,*args)
        r=joint_run(json.loads(f),json.loads(t),a.site,a.date,extra_diagnostic=extra)
        r["schema"]="geo-obs-observability/0.1"
        r["scope"]="Retrospective geometric observability development only; no cloud forecast or validated probability."
    except Exception as exc:
        r={"schema":"geo-obs-observability/0.1","site":a.site,"date":a.date,"gate":"ERROR","ledger_eligible":False,**safe_error(exc)}
    r["fsc_manifest_sha256"]=sha(f);r["tcd_manifest_sha256"]=sha(t);r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as o:
        json.dump(r,o,indent=2,allow_nan=False);o.write("\n")
    print("observability gate="+r["gate"])
    return 0 if r["gate"]=="COMPLETE_DIAGNOSTIC" else 2

if __name__=="__main__":
    raise SystemExit(main())
