"""Bounded retrospective Météo-France AROME native snow probe (not operational)."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

CYCLE = "2026-12-20T06:00:00Z"
LEAD = 1
ROOT = "https://meteofrance-pnt.s3.rbx.io.cloud.ovh.net/pnt/"
PACKAGES = ("SP2", "SP1")
LIMIT = 64 * 1024 * 1024
POINTS = {"masella": (42.35,1.90), "la_molina": (42.3361,1.9405),
          "font_romeu": (42.5047,2.0392), "les_angles": (42.5772,2.0747)}


def url(package):
    if package not in PACKAGES:
        raise ValueError("outside fixed pilot")
    return ROOT + f"{CYCLE}/arome/001/{package}/arome__001__{package}__01H__{CYCLE}.grib2"


def get(source):
    if source not in {url(p) for p in PACKAGES}:
        raise ValueError("outside fixed pilot")
    with urlopen(Request(source,headers={"User-Agent":"MeteoPortinatx AROME snow research/1"}),timeout=90) as response:
        if response.geturl()!=source:
            raise ValueError("unexpected redirect")
        if int(response.headers.get("Content-Length",0))>LIMIT:
            raise ValueError("byte limit exceeded")
        raw=response.read(LIMIT+1)
    if not raw or len(raw)>LIMIT:
        raise ValueError("empty or oversized package")
    return raw


def validate(meta):
    if (meta["centre"]!="lfpw" or meta["dataDate"]!=20261220 or meta["dataTime"]!=600
            or meta["validityDate"]!=20261220 or meta["validityTime"]!=700
            or meta["stepType"]!="accum" or meta["stepUnits"]!=1
            or meta["startStep"]!=0 or meta["endStep"]!=LEAD
            or meta["shortName"]!="tsnowp" or meta["typeOfLevel"] not in ("surface","SOL")
            or meta["level"]!=0 or meta["units"].replace(" ","") not in ("kgm**-2","kgm-2","kg/m^2","kgm^-2")
            or meta["gridType"]!="regular_ll"
            or any(abs(meta[key]-.01)>1e-8 for key in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees"))):
        raise ValueError("native snow metadata mismatch")


def decode(path):
    import eccodes as e
    keys=("centre","dataDate","dataTime","validityDate","validityTime","stepType","stepUnits",
          "startStep","endStep","shortName","typeOfLevel","level","units","gridType",
          "iDirectionIncrementInDegrees","jDirectionIncrementInDegrees",
          "discipline","parameterCategory","parameterNumber","name")
    inventory=[]
    rows=[]
    with path.open("rb") as stream:
        while True:
            gid=e.codes_grib_new_from_file(stream)
            if gid is None:
                break
            try:
                short=e.codes_get(gid,"shortName")
                inventory.append({"shortName":short,"name":e.codes_get(gid,"name"),
                                  "typeOfLevel":e.codes_get(gid,"typeOfLevel")})
                if short!="tsnowp":
                    continue
                metadata={key:e.codes_get(gid,key) for key in keys}
                validate(metadata)
                samples={}
                for name,(lat,lon) in POINTS.items():
                    point=e.codes_grib_find_nearest(gid,lat,lon)[0]
                    value=float(point["value"])
                    if not math.isfinite(value) or value<0 or value>=1e6:
                        raise ValueError("invalid native snow mass")
                    # Nearest cell must be within one native grid step on each axis.
                    native_lon=(float(point["lon"])+180)%360-180
                    if abs(float(point["lat"])-lat)>.011 or abs(native_lon-lon)>.011:
                        raise ValueError("unexpected spatial support")
                    samples[name]={"native_lat":float(point["lat"]),"native_lon":native_lon,
                                   "snowfall_water_equivalent_kg_m2":value}
                rows.append({"metadata":metadata,"samples":samples})
            finally:
                e.codes_release(gid)
    if len(rows)>1:
        raise ValueError("ambiguous duplicate snow fields")
    return {"inventory":inventory,"snow_fields":rows}


def run(out,getter=get,decoder=decode):
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":"arome-native-snow-probe/1","source":"Météo-France","licence":"Licence Ouverte 2.0",
            "requested_cycle":CYCLE,"requested_lead_h":LEAD,"grid_degrees":.01,
            "acquired_at":datetime.now(timezone.utc).isoformat(),"retrospective":True,"operational":False,
            "state":"UNKNOWN","attempts":[]}
    for package in PACKAGES:
        source=url(package)
        attempt={"package":package,"url":source,"state":"UNKNOWN"}
        report["attempts"].append(attempt)
        try:
            raw=getter(source)
            if not raw or len(raw)>LIMIT:
                raise ValueError("empty or oversized package")
            path=out/f"{package}.grib2"
            path.write_bytes(raw)
            attempt.update(bytes=len(raw),sha256=sha256(raw).hexdigest())
            if not raw.startswith(b"GRIB") or not raw.endswith(b"7777"):
                raise ValueError("not a complete GRIB response")
            result=decoder(path)
            attempt.update(result)
            if result["snow_fields"]:
                attempt["state"]="NATIVE_FIELD_VERIFIED"
                report["state"]="NATIVE_FIELD_VERIFIED"
                break
            attempt["state"]="FIELD_NOT_FOUND"
        except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:
            attempt["error_type"]=type(exc).__name__
            if isinstance(exc,HTTPError):
                attempt["http_status"]=exc.code
                if exc.code==429:
                    break
    report["snow_depth_cm"]=None
    report["note"]="Water-equivalent mass, not snow depth or prospective skill; frozen first-hour lead only."
    (out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(report,allow_nan=False))
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(p.parse_args().out)
