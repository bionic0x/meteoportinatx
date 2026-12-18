"""RC1.4 independent Open-Meteo radiation probe; no operational ingestion."""
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from alp_validation import archive, canonical, sha

MODELS=("ecmwf_ifs025","ncep_gfs_seamless","icon_eu","meteofrance_arome_france_hd")
FIELDS={"shortwave_radiation":"W/m²","direct_radiation":"W/m²",
        "diffuse_radiation":"W/m²","temperature_2m":"°C",
        "dew_point_2m":"°C","surface_pressure":"hPa","wind_speed_10m":"m/s",
        "precipitation":"mm","rain":"mm","snowfall":"cm"}
ENDPOINT="https://api.open-meteo.com/v1/forecast"


def request_url(model,lat,lon,elevation,days):
    if model not in MODELS or type(days) is not int or not 1<=days<=10:
        raise ValueError("unsupported model or horizon")
    if not all(type(x) in (float,int) and math.isfinite(x) for x in (lat,lon,elevation)) or not (-90<=lat<=90 and -180<=lon<=180 and 0<=elevation<=5000):
        raise ValueError("invalid point")
    return ENDPOINT+"?"+urlencode(dict(latitude=lat,longitude=lon,elevation=elevation,
        models=model,hourly=",".join(FIELDS),timezone="UTC",wind_speed_unit="ms",forecast_days=days))


def inspect(raw):
    obj=json.loads(raw)
    if obj.get("error"):
        raise ValueError("provider error")
    if obj.get("utc_offset_seconds")!=0:
        raise ValueError("UTC required")
    h=obj["hourly"]
    units=obj["hourly_units"]
    axis=[datetime.fromisoformat(t) for t in h["time"]]
    if not axis or any(t.tzinfo is not None for t in axis) or any((b-a).total_seconds()!=3600 for a,b in zip(axis,axis[1:])):
        raise ValueError("invalid UTC hourly axis")
    coverage={}
    for k,unit in FIELDS.items():
        v=h.get(k)
        actual=units.get(k)
        if v is None:
            state,count="ABSENT",0
        elif actual!=unit:
            state,count="UNIT_MISMATCH",0
        elif not isinstance(v,list) or len(v)!=len(axis):
            state,count="INVALID_LENGTH",0
        elif any(x is not None and (type(x) not in (int,float) or not math.isfinite(x)) for x in v):
            state,count="INVALID_VALUE",0
        else:
            count=sum(x is not None for x in v)
            state="COMPLETE" if count==len(axis) else "PARTIAL" if count else "ABSENT"
        coverage[k]={"state":state,"valid_hours":count,"unit":actual}
    # Coverage from the first provider hour, not a verified forecast lead.
    horizons={}
    for n in (24,48,72,240):
        horizons[str(n)]={}
        for k,c in coverage.items():
            v=h.get(k)
            count=sum(x is not None for x in v[:n]) if c["state"] in ("COMPLETE","PARTIAL") else 0
            horizons[str(n)][k]={"valid_hours":count,"requested_hours":n,
                                  "complete":count==n}
    return {"schema":"alp-radiation-probe/1","hours":len(axis),"coverage":coverage,
        "horizon_coverage":horizons,"horizon_basis":"first_provider_hour_not_verified_cycle",
        "first_valid_utc":axis[0].isoformat()+"Z","last_valid_utc":axis[-1].isoformat()+"Z",
        "downward_longwave_state":"NOT_ACQUIRED","energy_forcing_ready":False,
        "source_sha256":sha(raw),"provider_coordinates":{k:obj.get(k) for k in ("latitude","longitude","elevation")}}


def capture(root,model,lat,lon,elevation,days,opener=urlopen):
    url=request_url(model,lat,lon,elevation,days)
    started=datetime.now(timezone.utc)
    with opener(Request(url,headers={"User-Agent":"MeteoPortinatx-ALP/RC1.4 research"}),timeout=30) as resp:
        raw=resp.read(4_000_001)
    if len(raw)>4_000_000:
        raise ValueError("response too large")
    retrieved=datetime.now(timezone.utc)
    archive(root,raw)
    report=inspect(raw)
    obj=json.loads(raw)
    h=obj["hourly"]
    axis=[datetime.fromisoformat(t).replace(tzinfo=timezone.utc) for t in h["time"]]
    # Interval-ending fields: exclude intervals partly elapsed at retrieval.
    future=[i for i,t in enumerate(axis) if (t-retrieved).total_seconds()>=3600]
    prospective={}
    for n in (24,48,72,240):
        chosen=future[:n]
        prospective[str(n)]={}
        for k,c in report["coverage"].items():
            count=sum(h[k][i] is not None for i in chosen) if c["state"] in ("COMPLETE","PARTIAL") else 0
            prospective[str(n)][k]={"valid_hours":count,"requested_hours":n,"complete":count==n}
    result={**report,"future_interval_coverage":prospective,
        "future_basis":"complete_intervals_after_retrieval_not_verified_cycle",
        "model_requested":model,"request_url":url,
        "request_started_at":started.isoformat(),"retrieved_at":retrieved.isoformat(),
        "cycle_state":"UNVERIFIED","track":"experimental"}
    return {**result,"receipt_sha256":archive(root,canonical(result))}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--lat",type=float,required=True)
    p.add_argument("--lon",type=float,required=True)
    p.add_argument("--elevation",type=float,required=True)
    p.add_argument("--days",type=int,default=3)
    p.add_argument("--model",choices=MODELS,required=True)
    a=p.parse_args()
    print(json.dumps(capture(a.root,a.model,a.lat,a.lon,a.elevation,a.days),ensure_ascii=False))


if __name__=="__main__":
    main()
