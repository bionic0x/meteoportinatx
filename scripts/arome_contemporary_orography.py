"""Bounded same-product cross-cycle terrain audit. Not an independent vertical-datum proof."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlparse
from statistics import mean

from arome_terrain_discrepancy import read_pin, diagnose
from arome_xema_multicell import targets
from arome_xema_native_m2 import valid
from alp_radiation_preserve import download_original

# Fixed cycle, not a moving latest URL. Naming follows Météo-France's EURW1S40
# package catalogue. The object and its GRIB metadata must be checked at runtime.
CYCLE = "2026-12-20T12:00:00Z"
URL = ("https://meteofrance-pnt.s3.rbx.io.cloud.ovh.net/pnt/" + CYCLE
       + "/arome/0025/SP2/arome__0025__SP2__00H06H__" + CYCLE + ".grib2")
MAX_BYTES = 90 * 1024**2
TOLERANCE = 1.0


def fetch(path):
    digest=sha256()
    n=0
    with urlopen(Request(URL,headers={"User-Agent":"MeteoPortinatx bounded terrain audit/1"}),timeout=90) as response:
        final=response.geturl()
        if urlparse(final).scheme!="https" or urlparse(final).hostname!=urlparse(URL).hostname:
            raise ValueError("unexpected provider redirect")
        with path.open("xb") as out:
            while block:=response.read(1024**2):
                n+=len(block)
                if n>MAX_BYTES:raise ValueError("package limit exceeded")
                digest.update(block);out.write(block)
        info={"etag":response.headers.get("ETag"),"last_modified":response.headers.get("Last-Modified")}
    if not n:raise ValueError("empty package")
    return {"url":URL,"resolved_url":final,"bytes":n,"sha256":digest.hexdigest(),**info}


def decode(path):
    import eccodes as e
    points=targets()
    fields=[]
    inventory={}
    with path.open("rb") as stream:
        while True:
            gid=e.codes_grib_new_from_file(stream)
            if gid is None:break
            try:
                meta={k:e.codes_get(gid,k) for k in ("centre","subCentre","discipline","parameterCategory",
                       "parameterNumber","typeOfLevel","level","shortName","name","units","dataDate","dataTime",
                       "endStep","stepUnits","stepType","gridType","generatingProcessIdentifier",
                       "tablesVersion","localTablesVersion","typeOfFirstFixedSurface")}
                if meta["centre"]!="lfpw" or meta["dataDate"]!=20261220 or meta["dataTime"]!=1200:
                    raise ValueError("wrong source/cycle")
                ident=str((meta["discipline"],meta["parameterCategory"],meta["parameterNumber"],meta["typeOfLevel"]))
                inventory[ident]=inventory.get(ident,0)+1
                if (meta["discipline"],meta["parameterCategory"])!=(0,3) or meta["parameterNumber"] not in (4,5,6,33,34):
                    continue
                if meta["typeOfLevel"]!="surface" or meta["level"]!=0 or meta["endStep"]!=0 or meta["stepType"]!="instant":
                    continue
                if meta["gridType"]!="regular_ll" or any(abs(e.codes_get(gid,k)-.025)>1e-8 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees")):
                    raise ValueError("wrong grid")
                if meta["parameterNumber"]==4:
                    if meta["units"].replace(" ","") not in ("m**2s**-2","m2s-2","m^2s^-2"):raise ValueError("geopotential units")
                    factor=1/9.80665
                else:
                    if meta["units"] not in ("m","gpm"):raise ValueError("height units")
                    factor=1
                samples=[]
                for key,(lat,lon) in sorted(points.items()):
                    pt=e.codes_grib_find_nearest(gid,lat,lon)[0]
                    cell=(round(float(pt["lat"]),6),round((float(pt["lon"])+180)%360-180,6))
                    if abs(cell[0]-lat)>.012501 or abs(cell[1]-lon)>.012501:raise ValueError("cell mismatch")
                    h=float(pt["value"])*factor
                    if not valid(h) or not -500<h<9000:raise ValueError("height QC")
                    samples.append({"key":list(key),"cell":list(cell),"height_m":h})
                fields.append({"metadata":meta,"grid_sha":e.codes_get(gid,"md5GridSection"),
                               "field_sha256":sha256(e.codes_get_message(gid)).hexdigest(),"samples":samples})
            finally:e.codes_release(gid)
    if not fields:raise ValueError("no surface height fields")
    return fields,inventory


def compare(model,fields):
    reports=[]
    for f in fields:
        official={tuple(x["key"]):x for x in f["samples"]}
        if len(official)!=100:raise ValueError("duplicate or missing samples")
        result=diagnose(model,official)
        p=f["metadata"]["parameterNumber"]
        reports.append({"parameter":p,"metadata":f["metadata"],"field_sha256":f["field_sha256"],
                        "diagnostic":result,"repeatability_1m":result["within_1m"]==100,
                        "same_parameter_repeat":p==6,
                        "explicit_altitude_parameter":p in (4,5,33)})
    return reports


def replay(out):
    old=read_pin(17424469474,download_original)
    receipt=json.loads(old["receipt.json"])
    if receipt["schema"]!="arome-xema-multicell/1":raise ValueError("wrong archive")
    model={}
    for s in receipt["stations"]:
        for c in s["candidates"]:
            key=(s["station"],*c["offset"])
            if key in model:raise ValueError("duplicate model cell")
            model[key]={"cell":c["cell"],"height_m":c["terrain_m"]}
    out.mkdir(parents=True,exist_ok=False)
    path=out/"SP2.grib2"
    source=fetch(path)
    fields,inventory=decode(path)
    reports=compare(model,fields)
    result={"schema":"arome-contemporary-orography/1","original_cycle":receipt["cycle"],
            "comparison_cycle":CYCLE,"source":source,"inventory":inventory,"fields":fields,
            "comparisons":reports,"checked_at":datetime.now(timezone.utc).isoformat(),
            "official_vertical_datum_verified":False,"m2s_enabled":False,"calibrated":False,
            "note":"Cross-cycle repetition of 0/3/6 is not independent datum evidence. Explicit altitude fields, if present, require product semantics review. Do not override #714 failed constant gate."}
    raw=json.dumps(result,sort_keys=True,allow_nan=False,indent=2)+"\n"
    (out/"receipt.json").write_text(raw,encoding="utf-8")
    print(json.dumps({"source":source,"comparisons":[{"parameter":x["parameter"],"all":x["diagnostic"]["all"],"within_1m":x["diagnostic"]["within_1m"],"same_parameter_repeat":x["same_parameter_repeat"]} for x in reports],"receipt_sha256":sha256(raw.encode()).hexdigest(),"m2s_enabled":False}))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    replay(p.parse_args().out)
