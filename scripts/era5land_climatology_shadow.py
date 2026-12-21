"""Join two immutable climatology cohorts without claiming identical December support."""
import argparse
import calendar
from hashlib import sha1,sha256
import io
import json
import math
from pathlib import Path
import zipfile
from alp_radiation_preserve import download_original

LEGACY_BLOB="73b17dcbed83a278de8cd3c31780a5950c61c01d"
PIN=(17455291618,5334,"f796877b5537fd17076ca70f4fd675a316f3de882304d2d5c002a50873875a3a")
EXT="36600a3421b2030a77b7c155aedab236e93db24b6097feb220184f09068e9f73"
RECEIPT="80cfd992aa9a4d136d584672bc242e5d5fb85835ba9ff518857b5ab4f83dcd0b"
EXPECTED={"pal_arinsal","ax3d_esqui","ascou_esqui","mijanes_esqui","camurac_esqui","puyvalador_esqui","baqueira","cerler","boi_taull","espot","port_aine","tavascan"}

def expected_days(m):
    return sum(calendar.monthrange(y,m)[1] for y in range(1991,2021))

def validate_point(p,complete):
    days=10958 if complete else 10957
    end="2020-12-31" if complete else "2020-12-30"
    if (p["n_days"],p["first_day"],p["last_day"])!=(days,"1991-01-01",end) or set(p["months"])!={str(m) for m in range(1,13)}:
        raise ValueError("period")
    if not all(math.isfinite(p[k]) for k in ("lat","lon","grid_lat","grid_lon")):
        raise ValueError("coordinates")
    for m in range(1,13):
        r=p["months"][str(m)]
        n=expected_days(m)-int(not complete and m==12)
        if r["n_days"]!=n or not 0<=r["n_wet"]<=n:raise ValueError("monthly coverage")
        v=r["precip_24h_mm"]
        if r["n_wet"]>=60:
            a=[v[k] for k in ("p50","p90","p95","p99","max")]
            if not all(type(x) in (float,int) and math.isfinite(x) and x>=1 for x in a) or a!=sorted(a):
                raise ValueError("quantile ordering")
    return end

def catalogue(old,new,receipt):
    for k in ("statistic","wet_day_mm","min_wet_days_per_month"):
        if old["values"][k]!=new["values"][k]:raise ValueError("definition")
    a,b=old["values"]["points"],new["values"]["points"]
    if len(a)!=34 or set(b)!=EXPECTED or set(a)&set(b) or receipt["captured"]!=12 or receipt["original_raw_archived"] is not False:raise ValueError("cohorts")
    rows={}
    for cohort,points,complete in (("legacy",a,False),("extension",b,True)):
        for pid,p in sorted(points.items()):
            end=validate_point(p,complete)
            rows[pid]={"cohort":cohort,"first_day":"1991-01-01","last_day":end,"n_days":p["n_days"],"point":p,"december_cross_cohort_comparable":False}
    return {"schema":"era5land-climatology-shadow/1","n_points":len(rows),"points":rows,"common_months":[str(m) for m in range(1,12)],"december_same_support":False,"daily_raw_extension_verified":False,"operational":False,"note":"Derived original cohorts retained verbatim; Jan-Nov share calendar support, December differs by one day; no synthetic truncation of aggregates, no snow climatology."}

def main():
    p=argparse.ArgumentParser();p.add_argument("--legacy",type=Path,required=True);p.add_argument("--out",type=Path,required=True);args=p.parse_args()
    raw=args.legacy.read_bytes()
    if sha1(("blob %d\0"%len(raw)).encode()+raw).hexdigest()!=LEGACY_BLOB:raise ValueError("legacy blob")
    aid,size,h=PIN;b=download_original(aid)
    if len(b)!=size or sha256(b).hexdigest()!=h:raise ValueError("ZIP identity")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        if z.testzip() is not None or set(z.namelist())!={"extension.json","receipt.json"} or len(z.namelist())!=2:raise ValueError("ZIP roster")
        ex,rec=z.read("extension.json"),z.read("receipt.json")
        if sha256(ex).hexdigest()!=EXT or sha256(rec).hexdigest()!=RECEIPT:raise ValueError("source members")
        result=catalogue(json.loads(raw),json.loads(ex),json.loads(rec))
    args.out.write_text(json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:result[k] for k in ("n_points","common_months","december_same_support","operational")}))

if __name__=="__main__":main()
