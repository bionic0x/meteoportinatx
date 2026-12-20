#!/usr/bin/env python3
"""Paired all-sky shortwave sensitivity, same native ECMWF member response."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import urlencode
import regional_grid_5d as grid
import regional_grid_phase as phase
import regional_grid_slr as slr
import regional_grid_snowpack as pack

FIELDS={k:v for k,v in slr.FIELDS.items() if not k.startswith("wind_")}
FIELDS.update(relative_humidity_2m="%",snowfall_water_equivalent="mm",shortwave_radiation="W/m²")
NODES=((42.5,2.0),(42.5,1.5))
UTC=dt.timezone.utc

def compare(ts,data,loc,start,end):
    a=pack.summarize(ts,data,loc,start,end)
    b=pack.summarize(ts,data,loc,start,end,radiation=True)
    return {"without_shortwave":a,"with_shortwave":b,
            "state":"COMPLETE" if a["complete_members"]==b["complete_members"]==phase.N else "UNKNOWN"}

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    start=(dt.datetime.now(UTC)+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+dt.timedelta(hours=72)
    report={"experimental":True,"calibrated":False,"cycle_utc":None,"model":slr.MODEL,
        "period":[start.isoformat(),end.isoformat()],"nodes":{},
        "note":"Paired same-response native-surface sensitivity. All-sky horizontal shortwave W/m2 hourly mean converted to MJ/m2; no additional atmospheric transmission. Additive degree-hour melt can double count energy. No longwave, local slope/shade, wind transport or observed initial snow."}
    for lat,lon in NODES:
        key=f"{lat},{lon}";r={"state":"UNKNOWN","requested_utc":dt.datetime.now(UTC).isoformat()}
        report["nodes"][key]=r
        q=urlencode({"latitude":lat,"longitude":lon,"elevation":"nan","cell_selection":"nearest",
            "models":slr.MODEL,"hourly":",".join(FIELDS),"timezone":"GMT","forecast_days":5})
        url="https://ensemble-api.open-meteo.com/v1/ensemble?"+q
        r["url"]=url
        try:
            raw=grid.read_with_retry(url,r)
            if len(raw)>20_000_000:raise ValueError("oversized")
            f=out/f"{lat}-{lon}.json";f.write_bytes(raw)
            r.update(file=f.name,sha256=hashlib.sha256(raw).hexdigest())
            payload=json.loads(raw)
            loc=[payload.get(k) for k in ("latitude","longitude","elevation")]
            if not all(grid.finite(v) for v in loc) or abs(lat-loc[0])>1e-4 or abs(lon-loc[1])>1e-4:raise ValueError("native node mismatch")
            r["location"]=loc
            r["shortwave_audit"]=phase.inspect_var(payload,"shortwave_radiation","W/m²")
            ts,data=slr.parse(payload,FIELDS)
            r.update(compare(ts,data,loc,start,end))
        except Exception as e:r["error"]=str(e)
        r["retrieved_utc"]=dt.datetime.now(UTC).isoformat()
        time.sleep(2)
    grid.write_json(out/"manifest.json",report)
    compact={}
    for k,r in report["nodes"].items():
        compact[k]={a:b for a,b in r.items() if a not in ("attempts","url","without_shortwave","with_shortwave")}
        for mode in ("without_shortwave","with_shortwave"):
            if mode in r:
                v=r[mode]
                compact[k][mode]={**{a:b for a,b in v.items() if a!="scenarios"},
                    "scenarios":{s:x["final"] for s,x in v["scenarios"].items()}}
    print(json.dumps({"period":report["period"],"nodes":compact},ensure_ascii=False,allow_nan=False))
    return any(r.get("file") for r in report["nodes"].values())

def selftest():
    from alp_snowpack import advance
    a,f=advance((30.,0.,.1),2,1,0,1.8,radiation_transmission=1.)
    b,g=advance((30.,0.,.1),2,1,0,0,radiation_transmission=1.)
    assert f["melt_mm"]>g["melt_mm"]
    assert abs(sum(a[:2])+f["runoff_mm"]-30)<1e-8
    print("shortwave sensitivity selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-shortwave-evidence"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if main(a.out) else 2)
