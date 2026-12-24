"""Read-only, bounded SEPI MTO_1H native acquisition and observed-hour sensitivity."""
import argparse
import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

ROOT = "https://thredds-su.ipsl.fr/thredds/fileServer/aeris_thredds/actrisfr_data/665029c8-82b8-4754-9ff4-d558e640b0ba"
STATIONS = {"66067402": "PUIGMAL-NIVOSE", "66204400": "CANIGOU-NIVOSE"}
YEARS = (2020, 2021, 2022)
UTC = timezone.utc

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def one(ds, standard_name, aliases, units):
    candidates = [(k, v) for k, v in ds.variables.items()
                  if (getattr(v, "standard_name", "") == standard_name or k in aliases)
                  and getattr(v, "units", "").strip().lower() in units and v.dimensions == ("time",)]
    if len(candidates) != 1:
        raise ValueError("unresolved variable " + standard_name)
    return candidates[0]

def data(v):
    import numpy as np
    return np.ma.asarray(v[:], dtype=float).filled(np.nan)

def es(t):
    return 6.112 * math.exp(17.62*t/(243.12+t))

def wetbulb(t, rh, p):
    e = es(t) * rh/100.
    lo, hi = max(-80., t-70), t
    for _ in range(35):
        mid = (lo+hi)/2
        if es(mid)-.00066*(1+.00115*mid)*p*(t-mid) > e:
            hi=mid
        else:
            lo=mid
    return (lo+hi)/2

def summary(samples, planned, threshold, delta):
    eligible=known=0
    runs=[]
    run=0
    for t in planned:
        v=samples.get(t)
        if v is not None:
            known+=1
        if v is not None and v+delta <= threshold:
            eligible+=1
            run+=1
        elif run:
            runs.append(run)
            run=0
    if run:
        runs.append(run)
    return {"planned_hour_labels":len(planned),"known_hour_labels":known,"eligible_hour_labels":eligible,
            "coverage":known/len(planned),"runs_at_least_four_labels":sum(v>=4 for v in runs),
            "labels_in_runs_ge4":sum(v for v in runs if v>=4),"longest_run_labels":max(runs,default=0),
            "interval_duration_certified":False}

def analyse(path, year):
    import numpy as np
    from netCDF4 import Dataset, num2date
    result={}
    with Dataset(path) as ds:
        result["variables"]={k:{"units":getattr(v,"units",None),"standard_name":getattr(v,"standard_name",None),
                                "cell_methods":getattr(v,"cell_methods",None),"dimensions":list(v.dimensions)}
                             for k,v in ds.variables.items()}
        result["global_attrs"]={k:str(ds.getncattr(k))[:500] for k in ds.ncattrs()}
        try:
            t=ds.variables["time"]
            dates=num2date(t[:],t.units,calendar=getattr(t,"calendar","standard"),only_use_cftime_datetimes=False)
            stamps=[]
            for x in dates:
                d=datetime(x.year,x.month,x.day,x.hour,x.minute,x.second,x.microsecond,tzinfo=UTC)
                if d.minute or d.second or d.microsecond:
                    raise ValueError("not exact hourly labels")
                stamps.append(d)
            if len(set(stamps))!=len(stamps) or stamps!=sorted(stamps):
                raise ValueError("duplicate or nonmonotone labels")
            tk,tv=one(ds,"air_temperature",("ta",),{"k","kelvin"})
            hk,hv=one(ds,"relative_humidity",("hur","rh","hu"),{"%","percent","1"})
            T=data(tv)-273.15
            RH=data(hv)*(100 if hv.units.strip()=="1" else 1)
            pressure_basis="MEASURED_STATION_PRESSURE"
            try:
                pk,pv=one(ds,"surface_air_pressure",("ps","pres","p"),{"pa","hpa","mbar"})
                P=data(pv)/(100 if pv.units.lower()=="pa" else 1)
            except ValueError:
                elevations=[]
                for k,v in ds.variables.items():
                    if (getattr(v,"standard_name","") in ("altitude","height_above_mean_sea_level") or k in ("altitude","station_altitude")) and getattr(v,"units","").lower() in ("m","meter","metre") and v.size==1:
                        h=float(data(v).flat[0])
                        if math.isfinite(h) and 0<=h<=4000:
                            elevations.append(h)
                if not elevations or max(elevations)-min(elevations)>.1:
                    raise ValueError("native station altitude or pressure not resolved")
                h=elevations[0]
                P=np.full(T.shape,1013.25*(1-2.25577e-5*h)**5.25588)
                pk=None
                pressure_basis="STANDARD_ATMOSPHERE_FROM_NATIVE_ELEVATION"
            if not (len(stamps)==len(T)==len(RH)==len(P)):
                raise ValueError("time support mismatch")
            start=datetime(year,1,1,tzinfo=UTC); end=datetime(year+1,1,1,tzinfo=UTC)
            planned=[start+timedelta(hours=i) for i in range(int((end-start).total_seconds()/3600))]
            if any(not start<=t<end for t in stamps):
                raise ValueError("outside requested year")
            samples={}
            for t,ta,rh,p in zip(stamps,T,RH,P):
                if all(math.isfinite(x) for x in (ta,rh,p)) and -60<=ta<=40 and 0<rh<=100 and 500<=p<=1100:
                    samples[t]=wetbulb(float(ta),float(rh),float(p))
            result.update(status="HOURLY_LABEL_SENSITIVITY",native_time_count=len(stamps),
                          temp_field=tk,rh_field=hk,pressure_field=pk,pressure_basis=pressure_basis,
                          scenarios={str(th):{str(d):summary(samples,planned,th,d) for d in (0,1,2,3)} for th in (-2,-4,-6)},
                          source_qc_certified=False,interval_support_certified=False)
        except Exception as e:
            result.update(status="METADATA_ONLY",reason=str(e)[:200])
    return result

def run(out):
    out.mkdir(parents=True,exist_ok=False)
    report={"scope":"historical observed-label sensitivity; no production, forecast or climate projection","sources":[]}
    for code,name in STATIONS.items():
        for year in YEARS:
            filename=f"{code}_{name}_MTO_1H_{year}.nc"
            url=f"{ROOT}/{year}/{filename}"
            row={"station":code,"year":year,"url":url,"status":"UNKNOWN"}
            report["sources"].append(row)
            try:
                with urlopen(Request(url,headers={"User-Agent":"MeteoPortinatx research"}),timeout=45) as r:
                    if urlsplit(r.geturl()).hostname!="thredds-su.ipsl.fr":
                        raise ValueError("unexpected source host")
                    raw=r.read(8_000_001)
                    if len(raw)>8_000_000 or not raw:
                        raise ValueError("file cap")
                    row.update(http=r.status,bytes=len(raw),sha256=sha(raw))
                p=out/filename
                p.write_bytes(raw)
                row["file"]=filename
                row.update(analyse(p,year))
            except Exception as e:
                row.update(error_type=type(e).__name__,http_error=getattr(e,"code",None))
    (out/"manifest.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps([{"station":r["station"],"year":r["year"],"status":r["status"],"error":r.get("error_type")} for r in report["sources"]]))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    run(p.parse_args().out)
