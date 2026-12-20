"""One bounded AROME 0.025 degree native profile pilot, distinct from 0.01 snow."""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from arome_native_snow_series import CYCLE, INIT, POINTS, ROOT

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from pirineo import kuchera_slr  # noqa: E402

LEVELS=(1000,950,925,900,850,800,750,700,650,600,550,500)
PACKAGES={"IP1":1200*1024**2,"SP2":200*1024**2,"SP1":200*1024**2}
ORIGINALS={"IP1":(548626660,"c86294beb38112745208c41412d9295b9952b5225da2495e36ed721ed14591cb"),
           "SP2":(50442895,"e4c94c84f4cd6e8f5cea784db1a127ebd5ecb6282b82ff4cf6202cd8e7c425ca")}


def original(package,folder):
    path=folder/f"{package}.grib2"
    size,expected=ORIGINALS[package]
    with path.open("rb") as f:
        digest=__import__("hashlib").file_digest(f,"sha256").hexdigest()
    if path.stat().st_size!=size or digest!=expected:
        raise ValueError("archived package identity mismatch")
    return path,{"bytes":size,"sha256":digest,"url":url(package),"origin":"ARCHIVED_ORIGINAL_17373476432"}


def valid(v):
    return type(v) in (float,int) and math.isfinite(v)


def slr_profile(sp_pa,t2m,levels):
    if not valid(sp_pa) or not 55000<sp_pa<=110000 or not valid(t2m) or not 180<t2m<330:
        return {"state":"UNKNOWN","reason":"SURFACE_SUPPORT"}
    ps=sp_pa/100
    expected=[p for p in LEVELS if p<ps]
    if len(expected)<2 or ps-expected[0]>100:
        return {"state":"UNKNOWN","reason":"PRESSURE_SUPPORT"}
    heights=[];temps=[t2m]
    for p in expected:
        row=levels.get(p,{})
        t,z=row.get("t"),row.get("z")
        if not valid(t) or not 180<t<330 or not valid(z):
            return {"state":"UNKNOWN","reason":"MISSING_ABOVE_GROUND_LEVEL","level_hpa":p}
        heights.append(z/9.80665)
        temps.append(t)
    if any(b<=a for a,b in zip(heights,heights[1:])):
        return {"state":"UNKNOWN","reason":"NONMONOTONIC_HEIGHT"}
    return {"state":"EXPERIMENTAL","slr":kuchera_slr(max(temps)),"tmax_k":max(temps),
            "surface_pressure_pa":sp_pa,"levels_hpa":expected,"heights_m":heights,
            "method":"Kuchera repository formula, native surface to 500 hPa",
            "density_kg_m3":1000/kuchera_slr(max(temps))}


def url(package):
    if package not in PACKAGES:
        raise ValueError("outside fixed pilot")
    return ROOT+f"{CYCLE}/arome/0025/{package}/arome__0025__{package}__00H06H__{CYCLE}.grib2"


def download(package,path):
    source=url(package)
    limit=PACKAGES[package]
    n=0;h=sha256()
    with urlopen(Request(source,headers={"User-Agent":"MeteoPortinatx bounded profile pilot/1"}),timeout=120) as r:
        if r.geturl()!=source or int(r.headers.get("Content-Length",0))>limit:
            raise ValueError("unexpected URL or oversized package")
        with path.open("xb") as f:
            while True:
                block=r.read(1024**2)
                if not block:break
                n+=len(block)
                if n>limit:raise ValueError("byte limit exceeded")
                h.update(block);f.write(block)
    if n==0:raise ValueError("empty package")
    return {"bytes":n,"sha256":h.hexdigest(),"url":source}


def decode(path,package,rows):
    import eccodes as e
    inventory={};selected=0
    with path.open("rb") as f:
        while True:
            start=f.tell()
            gid=e.codes_grib_new_from_file(f)
            if gid is None:break
            try:
                short=e.codes_get(gid,"shortName")
                leveltype=e.codes_get(gid,"typeOfLevel")
                level=e.codes_get(gid,"level")
                ident=(short,leveltype,level)
                inventory[str(ident)]=inventory.get(str(ident),0)+1
                if package=="IP1":
                    if short not in ("t","z") or leveltype!="isobaricInhPa" or level not in LEVELS:continue
                    key=short;pressure=level
                elif short in ("sp","pres") and leveltype=="surface" and level==0:
                    key="sp";pressure=None
                elif short in ("2t","t2m","t") and leveltype=="heightAboveGround" and level==2:
                    key="t2m";pressure=None
                else:continue
                if e.codes_get(gid,"stepType")!="instant":continue
                lead=e.codes_get(gid,"endStep")
                if type(lead) is not int or not 0<=lead<=6:raise ValueError("lead mismatch")
                valid_at=INIT+timedelta(hours=lead)
                if (e.codes_get(gid,"centre")!="lfpw" or e.codes_get(gid,"dataDate")!=20261220 or
                        e.codes_get(gid,"dataTime")!=600 or e.codes_get(gid,"validityDate")!=int(valid_at.strftime("%Y%m%d")) or
                        e.codes_get(gid,"validityTime")!=int(valid_at.strftime("%H%M")) or
                        e.codes_get(gid,"stepUnits")!=1 or e.codes_get(gid,"gridType")!="regular_ll" or
                        any(abs(e.codes_get(gid,k)-.025)>1e-8 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees"))):
                    raise ValueError("native metadata mismatch")
                unit=e.codes_get(gid,"units").replace(" ","")
                if unit not in ({"t":{"K"},"t2m":{"K"},"z":{"m**2s**-2","m2s-2","m^2s^-2"},"sp":{"Pa"}}[key]):
                    raise ValueError("unit mismatch")
                field_sha=sha256(e.codes_get_message(gid)).hexdigest()
                selected+=1
                for name,(lat,lon) in POINTS.items():
                    pt=e.codes_grib_find_nearest(gid,lat,lon)[0]
                    cell=(round(float(pt["lat"]),6),round((float(pt["lon"])+180)%360-180,6))
                    if abs(cell[0]-lat)>.026 or abs(cell[1]-lon)>.026:raise ValueError("unexpected native cell")
                    v=float(pt["value"])
                    if not valid(v) or abs(v)>=1e8:raise ValueError("invalid native value")
                    row=rows.setdefault((name,lead),{"cell":cell,"levels":{},"sources":[]})
                    if row["cell"]!=cell:raise ValueError("profile cells differ")
                    dst=row if pressure is None else row["levels"].setdefault(pressure,{})
                    if key in dst:raise ValueError("duplicate native field")
                    dst[key]=v
                    row["sources"].append({"field":key,"pressure_hpa":pressure,"field_sha256":field_sha,"offset":start})
            finally:e.codes_release(gid)
    return {"selected_fields":selected,"inventory":inventory}


def run(out,archive):
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":"arome-native-thermal-slr/1","cycle":CYCLE,"grid_degrees":.025,
            "snow_grid_degrees":.01,"operational":False,"retrospective":True,
            "provider":"Météo-France","licence":"Licence Ouverte 2.0","packages":{},"points":{}}
    rows={}
    for package in PACKAGES:
        rec={"state":"UNKNOWN"};report["packages"][package]=rec
        try:
            if package in ORIGINALS:
                path,identity=original(package,archive)
                rec.update(identity)
            else:
                path=out/f"{package}.grib2"
                time.sleep(2)
                rec.update(download(package,path))
            local={}
            rec.update(decode(path,package,local))
            # Merge only complete decoded package; exact cell checks across products.
            for k,v in local.items():
                row=rows.setdefault(k,{"cell":v["cell"],"levels":{},"sources":[]})
                if row["cell"]!=v["cell"]:raise ValueError("package cell mismatch")
                for key in ("sp","t2m"):
                    if key in v:
                        if key in row:raise ValueError("duplicate surface field")
                        row[key]=v[key]
                for lev,fields in v["levels"].items():
                    if lev in row["levels"]:raise ValueError("duplicate pressure level")
                    row["levels"][lev]=fields
                row["sources"].extend(v["sources"])
            rec["state"]="VERIFIED"
        except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:
            rec["error_type"]=type(exc).__name__
            if isinstance(exc,HTTPError):
                rec["http_status"]=exc.code
                if exc.code in (401,403,429):break
    for name in POINTS:
        result=[]
        for lead in range(7):
            row=rows.get((name,lead),{})
            state=slr_profile(row.get("sp"),row.get("t2m"),row.get("levels",{})) if all(report["packages"].get(p,{}).get("state")=="VERIFIED" for p in PACKAGES) else {"state":"UNKNOWN","reason":"PACKAGE_SUPPORT"}
            result.append({"lead":lead,"valid_utc":(INIT+timedelta(hours=lead)).isoformat(),
                           "target":list(POINTS[name]),"profile":row,**state})
        report["points"][name]=result
    report["verified_profiles"]=sum(r["state"]=="EXPERIMENTAL" for rows_ in report["points"].values() for r in rows_)
    report["expected_profiles"]=28
    report["snow_depth_cm"]=None
    report["note"]="SLR of 0.025 native cell; not a 0.01 cell or snow depth prediction. Cross-grid representativeness and interval support separate."
    report["acquired_at"]=datetime.now(timezone.utc).isoformat()
    (out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"verified_profiles":report["verified_profiles"],"expected_profiles":28,
        "packages":{p:{k:v for k,v in d.items() if k!="inventory"} for p,d in report["packages"].items()}}))
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--archive",type=Path,required=True)
    a=p.parse_args()
    run(a.out,a.archive)
