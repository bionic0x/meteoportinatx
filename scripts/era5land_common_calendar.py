"""Offline replay of 12 exact ERA5-Land originals and common calendar.
No network, no raw publication, no modification of the legacy sidecar.
Usage: python scripts/era5land_common_calendar.py --original-dir ... --extension ... --out ...
"""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

PIN="f796877b5537fd17076ca70f4fd675a316f3de882304d2d5c002a50873875a3a"
EXPECTED={"pal_arinsal","ax3d_esqui","ascou_esqui","mijanes_esqui","camurac_esqui","puyvalador_esqui","baqueira","cerler","boi_taull","espot","port_aine","tavascan"}


def original(path, digest, size):
    raw=path.read_bytes()
    if len(raw)!=size or sha256(raw).hexdigest()!=digest:
        raise ValueError("archive identity")
    z=zipfile.ZipFile(io.BytesIO(raw))
    if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):
        raise ValueError("archive CRC")
    return z


def months(series):
    import numpy as np
    out={}
    for m in range(1,13):
        v=series[series.index.month==m]
        w=v[v>=1]
        q={f"p{k}":round(float(np.percentile(w,k)),1) for k in (50,90,95,99)} if len(w)>=60 else None
        if q is not None:q["max"]=round(float(w.max()),1)
        out[str(m)]={"n_days":len(v),"n_wet":len(w),"precip_24h_mm":q}
    return out


def replay(root, extension):
    import numpy as np
    import pandas as pd
    with original(extension,PIN,5334) as z:
        if set(z.namelist())!={"receipt.json","extension.json"}:raise ValueError("extension roster")
        ex=json.loads(z.read("extension.json"))["values"]
        rec=json.loads(z.read("receipt.json"))
    if set(ex["points"])!=EXPECTED or rec["captured"]!=12 or ex["wet_day_mm"]!=1 or ex["min_wet_days_per_month"]!=60:
        raise ValueError("source roster or definition")
    rows={}
    full_index=pd.date_range("1991-01-01","2021-01-01 23:00:00",freq="h")
    for p in rec["rows"]:
        pid=p["id"]
        if pid not in EXPECTED or pid in rows or p["state"]!="CAPTURED":raise ValueError("source identity")
        path=root/f"era5land-{pid}-1991-2020-{p['sha256']}.download"
        with original(path,p["sha256"],p["bytes"]) as z:
            names=z.namelist()
            if len(names)!=1 or not names[0].endswith(".csv"):raise ValueError("CSV roster")
            d=pd.read_csv(z.open(names[0]),parse_dates=["valid_time"])
        if list(d.columns)!=["valid_time","tp","latitude","longitude"] or not pd.DatetimeIndex(d.valid_time).equals(full_index):
            raise ValueError("hourly support")
        if not np.isfinite(d[["tp","latitude","longitude"]].to_numpy()).all():
            raise ValueError("nonfinite original")
        if d.latitude.nunique()!=1 or d.longitude.nunique()!=1:raise ValueError("grid identity")
        src=ex["points"][pid]
        if abs(d.latitude.iloc[0]-src["grid_lat"])>1e-8 or abs(d.longitude.iloc[0]-src["grid_lon"])>1e-8:
            raise ValueError("grid coordinate mismatch")
        if d.tp.min() < -1e-6:raise ValueError("negative precipitation beyond numeric tolerance")
        s=d.set_index("valid_time").tp.clip(lower=0)*1000
        s.index-=pd.Timedelta(hours=1)
        count=s.resample("D").count().loc["1991":"2020"]
        if len(count)!=10958 or not (count==24).all():raise ValueError("daily support")
        v=s.resample("D").sum().loc["1991":"2020"].round(2)
        reproduced=months(v)
        if reproduced!=src["months"]:raise ValueError("frozen extension mismatch: "+pid)
        common=v.loc[:"2020-12-30"]
        if len(common)!=10957:raise ValueError("common calendar")
        rows[pid]={"raw_sha256":p["sha256"],"hours":len(d),
                   "full_days":len(v),"common_days":len(common),
                   "full_months_reproduced":12,"excluded_day_mm":float(v.iloc[-1]),
                   "months":months(common)}
    if set(rows)!=EXPECTED:raise ValueError("missing originals")
    return {"schema":"era5land-common-calendar-replay/1","operational":False,
            "source_extension_sha256":PIN,"points":rows,"full_months_reproduced":144,
            "hours":sum(r["hours"] for r in rows.values()),
            "calendar":["1991-01-01","2020-12-30"],
            "legacy_raw_verified":False,"daily_round_mm":.01,
            "wet_day_mm":1,"negative_roundoff_clipped":True,
            "hourly_label":"end of previous hour","numpy":np.__version__,"pandas":pd.__version__,
            "note":"Extension originals reproduced on same calendar as legacy derived catalogue. Not independent replay of the 34 legacy raw series."}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--original-dir",type=Path,required=True)
    p.add_argument("--extension",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=replay(a.original_dir,a.extension)
    with a.out.open("x",encoding="utf-8") as f:json.dump(d,f,sort_keys=True,allow_nan=False,indent=2);f.write("\n")
