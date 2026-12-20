"""Bounded same-cycle native water-equivalent comparison, not a skill score."""
import argparse
from datetime import timedelta
from hashlib import sha256
import json
import math
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from arome_native_snow_series import CYCLE, INIT, POINTS, FIRST_SHA, decode, reconstruct, envelope
from geo05_grandvalira_ifs_fields import read_index, read_field

IFS_ROOT="https://data.ecmwf.int/forecasts/20261220/06z/ifs/0p25/oper/"
ICON_ROOT="https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p/"
ICON_FIELDS={"SNOW_GSP":(0,1,56),"SNOW_CON":(0,1,55)}
MAX_BYTES=8*1024*1024
ICON_FIRST_SHA='07a2b08e27f2c62bc5ffae9164851ecd9082ffba293f8a8345f710cf6b36a0f6'
ICON_CELLS=768608
ICON_UUID='832c1507fbc73eb384139890094d2c60'


def digest(raw):
    return sha256(raw).hexdigest()


def select_ifs(index,lead):
    rows=[json.loads(line) for line in index.decode("utf-8").splitlines() if line.strip()]
    candidates=[r for r in rows if r.get("param")=="sf" and r.get("levtype")=="sfc"
                and str(r.get("date"))=="20261220" and str(r.get("time")).zfill(4)=="0600"
                and str(r.get("step")).split("-")[-1]==str(lead)
                and r.get("stream")=="oper" and r.get("type")=="fc"]
    if len(candidates)!=1:
        raise ValueError("missing or ambiguous IFS sf field")
    row=candidates[0]
    if type(row["_offset"]) is not int or row["_offset"]<0 or type(row["_length"]) is not int or not 20<=row["_length"]<=MAX_BYTES:
        raise ValueError("invalid native byte range")
    return row


def icon_url(field,lead):
    if field not in ICON_FIELDS or lead not in (1,3):
        raise ValueError("outside bounded comparison")
    return ICON_ROOT+f"{field}/r/2026-12-20T06%3A00/s/PT{lead:03d}H00M.grib2"


def get(url):
    with urlopen(Request(url,headers={"User-Agent":"MeteoPortinatx native snowfall contrast/1"}),timeout=45) as r:
        if int(r.headers.get("Content-Length",0))>MAX_BYTES:
            raise ValueError("oversized native field")
        raw=r.read(MAX_BYTES+1)
    if not raw or len(raw)>MAX_BYTES:
        raise ValueError("invalid native field size")
    return raw


def grid_section(raw):
    if envelope(raw)!=1:
        raise ValueError("one GRIB field required")
    i=16
    while i<len(raw)-4:
        size=int.from_bytes(raw[i:i+4],"big")
        if size<5 or i+size>len(raw)-4:
            raise ValueError("invalid GRIB section")
        section=raw[i:i+size]
        if section[4]==3:
            return section
        i+=size
    raise ValueError("missing grid section")


def icon_grid_key(raw):
    sec=grid_section(raw)
    if (len(sec)!=35 or int.from_bytes(sec[12:14],"big")!=101
            or int.from_bytes(sec[6:10],"big")!=ICON_CELLS
            or sec[-16:].hex()!=ICON_UUID):
        raise ValueError("unexpected ICON native grid identity")
    return sec


def coordinate_identity(axis):
    if axis not in ("CLAT","CLON"):
        raise ValueError("unsupported coordinate axis")
    return (0,191,1 if axis=="CLAT" else 2)


def decode_coords(raw,axis,grid):
    import eccodes as e
    import numpy as np
    if icon_grid_key(raw)!=grid:
        raise ValueError("coordinate grid differs")
    gid=e.codes_new_from_message(raw)
    try:
        # DWD ICON database manual, Table 5.1: GRIB output CLAT/CLON
        # are degrees N/E, not the radians of the NetCDF input grid.
        # Native cell UUID and section 3 already match the original snow field.
        identity=tuple(e.codes_get(gid,k) for k in ("discipline","parameterCategory","parameterNumber"))
        if e.codes_get(gid,"centre")!="edzw" or identity!=coordinate_identity(axis):
            raise ValueError("coordinate field identity mismatch")
        if e.codes_get(gid,"dataDate")!=20261220 or e.codes_get(gid,"dataTime")!=600:
            raise ValueError("coordinate cycle differs")
        v=np.asarray(e.codes_get_values(gid),dtype=float)
        limit=90 if axis=="CLAT" else 360
        if v.shape!=(ICON_CELLS,) or not np.isfinite(v).all() or np.max(np.abs(v))>limit:
            raise ValueError("invalid coordinate vector")
        return v
    finally:
        e.codes_release(gid)


def nearest_indices(latitudes,longitudes):
    import numpy as np
    phi=np.radians(latitudes); lam=np.radians(longitudes)
    result={}
    for name,(lat,lon) in POINTS.items():
        p=np.radians(lat); l=np.radians(lon)
        a=np.sin((phi-p)/2)**2+np.cos(phi)*np.cos(p)*np.sin((lam-l)/2)**2
        k=int(np.argmin(a))
        distance=float(6371.0088*2*np.arcsin(np.sqrt(np.clip(a[k],0,1))))
        if not math.isfinite(distance) or distance>15:
            raise ValueError("native grid point too distant")
        result[name]={"index":k,"lat":float(latitudes[k]),"lon":float(longitudes[k]),"distance":distance}
    return result


def decode_field(raw,model,field,lead,grid=None,indices=None):
    import eccodes as e
    if envelope(raw)!=1:
        raise ValueError("expected one field")
    gid=e.codes_new_from_message(raw)
    try:
        keys=("centre","dataDate","dataTime","validityDate","validityTime","stepType","stepUnits",
              "startStep","endStep","shortName","paramId","typeOfLevel","level","units","gridType",
              "discipline","parameterCategory","parameterNumber")
        m={k:e.codes_get(gid,k) for k in keys}
        valid=INIT+timedelta(hours=lead)
        if (m["dataDate"]!=20261220 or m["dataTime"]!=600
                or m["validityDate"]!=int(valid.strftime("%Y%m%d"))
                or m["validityTime"]!=int(valid.strftime("%H%M"))
                or m["stepType"]!="accum" or m["stepUnits"]!=1
                or m["startStep"]!=0 or m["endStep"]!=lead
                or m["typeOfLevel"]!="surface" or m["level"]!=0):
            raise ValueError("cycle or temporal support mismatch")
        if model=="IFS":
            if m["centre"]!="ecmf" or m["shortName"]!="sf" or m["paramId"]!=144 or m["units"]!="m of water equivalent":
                raise ValueError("IFS native snowfall identity mismatch")
            scale=1000.; distance_limit=30.
        else:
            identity=tuple(m[k] for k in ("discipline","parameterCategory","parameterNumber"))
            if m["centre"]!="edzw" or identity!=ICON_FIELDS[field] or m["units"].replace(" ","") not in ("kgm**-2","kgm-2","kg/m^2","kgm^-2"):
                raise ValueError("ICON native snowfall identity mismatch")
            scale=1.; distance_limit=15.
        samples={}
        if model=="ICON-EU":
            if grid is None or indices is None or icon_grid_key(raw)!=grid:
                raise ValueError("verified CLAT/CLON required")
            values=e.codes_get_values(gid)
            if len(values)!=ICON_CELLS:
                raise ValueError("native vector size differs")
        for name,(lat,lon) in POINTS.items():
            if model=="ICON-EU":
                pt=indices[name].copy()
                pt["value"]=values[pt["index"]]
            else:
                pt=e.codes_grib_find_nearest(gid,lat,lon)[0]
            value=float(pt["value"])*scale
            distance=float(pt["distance"])
            if not math.isfinite(value) or not 0<=value<1e6 or not math.isfinite(distance) or not 0<=distance<=distance_limit:
                raise ValueError("invalid or distant native cell")
            samples[name]={"target":[lat,lon],"cell":[float(pt["lat"]),(float(pt["lon"])+180)%360-180],
                           "distance_km":distance,"kg_m2":value}
        return {"metadata":m,"samples":samples,"field_sha256":digest(raw)}
    finally:
        e.codes_release(gid)


def compare_window(arome,model,lead,fields):
    """0–N h same start/end; never compare a three-hour sum to a one-hour value."""
    required=["sf"] if model=="IFS" else list(ICON_FIELDS)
    if set(fields)!=set(required):
        return {"model":model,"lead":lead,"state":"UNKNOWN_MISSING_COMPONENT","pairs":[]}
    pairs=[]
    for name in POINTS:
        intervals=arome[name]["intervals"][:lead]
        if len(intervals)!=lead or any(r["state"]!="VERIFIED" for r in intervals):
            continue
        if len({tuple(r["cell"]) for r in intervals})!=1:
            continue
        rows=[fields[f]["samples"][name] for f in required]
        if len({tuple(r["cell"]) for r in rows})!=1:
            continue
        a=math.fsum(r["kg_m2"] for r in intervals)
        b=math.fsum(r["kg_m2"] for r in rows)
        pairs.append({"point":name,"start_utc":INIT.isoformat(),"end_utc":(INIT+timedelta(hours=lead)).isoformat(),
                      "arome_kg_m2":a,"other_kg_m2":b,"difference_kg_m2":a-b,
                      "arome_cell":intervals[0]["cell"],"other_cell":rows[0]["cell"],
                      "other_distance_km":rows[0]["distance_km"],
                      "source_sha256":[fields[f]["field_sha256"] for f in required]})
    return {"model":model,"lead":lead,"state":"COMMON_SUPPORT" if pairs else "UNKNOWN_NO_AROME_INTERVAL",
            "pairs":pairs,"common_points":len(pairs),"skill_verified":False}


def run(first,out,icon_first):
    out.mkdir(parents=True,exist_ok=False)
    raw=first.read_bytes()
    if digest(raw)!=FIRST_SHA:
        raise ValueError("original AROME first-hour SHA mismatch")
    (out/"arome-first-reference.json").write_text(json.dumps({"artifact":17369355321,"sha256":FIRST_SHA})+"\n")
    arome=reconstruct([{"lead":1,"state":"VERIFIED",**decode(raw,1)}])
    captures=[]; results=[]; stopped=False
    import eccodes as e
    grid=None;indices=None
    original=icon_first.read_bytes()
    if digest(original)!=ICON_FIRST_SHA:
        raise ValueError("original ICON field SHA mismatch")
    (out/"ICON-EU-1-SNOW_GSP.grib2").write_bytes(original)
    grid=icon_grid_key(original)
    coords={}
    for axis in ("CLAT","CLON"):
        row={"model":"ICON-EU","field":axis,"state":"UNKNOWN"}
        captures.append(row)
        if stopped:
            continue
        try:
            time.sleep(2)
            source=ICON_ROOT+f"{axis}/r/2026-12-20T06%3A00/s/PT000H00M.grib2"
            row["url"]=source
            raw=get(source)
            (out/f"{axis}.grib2").write_bytes(raw)
            row.update(sha256=digest(raw),bytes=len(raw))
            coords[axis]=decode_coords(raw,axis,grid)
            row["state"]="VERIFIED"
        except (OSError,ValueError,RuntimeError,KeyError,TypeError,e.CodesInternalError) as exc:
            row["error_type"]=type(exc).__name__
            if isinstance(exc,HTTPError):
                row["http_status"]=exc.code
                if exc.code in (401,403,429):
                    stopped=True
    if set(coords)=={"CLAT","CLON"}:
        indices=nearest_indices(coords["CLAT"],coords["CLON"])
        (out/"icon-grid-receipt.json").write_text(json.dumps({"uuid":ICON_UUID,"cells":ICON_CELLS,"indices":indices,
            "coordinate_sha256":{r["field"]:r["sha256"] for r in captures if r["state"]=="VERIFIED"}},indent=2)+"\n")

    for model,lead in (("ICON-EU",1),("ICON-EU",3),("IFS",3)):
        fields={}
        for field in (["sf"] if model=="IFS" else ICON_FIELDS):
            row={"model":model,"lead":lead,"field":field,"state":"UNKNOWN"}
            captures.append(row)
            if stopped:
                row["reason"]="NOT_REQUESTED_AFTER_ACCESS_LIMIT";continue
            try:
                time.sleep(2)
                if model=="IFS":
                    base=IFS_ROOT+f"20261220060000-{lead}h-oper-fc"
                    idx=read_index(base+".index")
                    (out/f"ifs-{lead}.index").write_bytes(idx)
                    entry=select_ifs(idx,lead)
                    row["index_sha256"]=digest(idx)
                    row["index_record"]=entry
                    time.sleep(2)
                    data,header=read_field(base+".grib2",entry["_offset"],entry["_length"])
                    row["content_range"]=header;row["url"]=base+".grib2"
                else:
                    if indices is None:
                        row["reason"]="UNKNOWN_NATIVE_COORDINATES"
                        continue
                    source=icon_url(field,lead);row["url"]=source
                    if field=="SNOW_GSP" and lead==1:
                        data=original;row["origin"]="ARCHIVED_ORIGINAL_17370711646"
                    else:
                        data=get(source)
                path=out/f"{model}-{lead}-{field}.grib2"
                path.write_bytes(data)
                row.update(sha256=digest(data),bytes=len(data),file=path.name)
                fields[field]=decode_field(data,model,field,lead,grid,indices)
                row.update(state="VERIFIED",decoded=fields[field])
            except (OSError,ValueError,RuntimeError,KeyError,TypeError,e.CodesInternalError) as exc:
                row["error_type"]=type(exc).__name__
                if isinstance(exc,HTTPError):
                    row["http_status"]=exc.code
                    if exc.code in (401,403,429):
                        stopped=True
        results.append(compare_window(arome,model,lead,fields))
    report={"schema":"arome-native-model-contrast/1","cycle":CYCLE,"retrospective":True,
            "operational":False,"skill_verified":False,"arome_first_sha256":FIRST_SHA,
            "captures":captures,"comparisons":results,
            "note":"IFS 0–3 h and ICON 0–3 h preserved for later exact replay; only AROME +1 h original available here. Native target cells differ; no depth or skill inference."}
    (out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"comparisons":results,"captures":[{k:v for k,v in x.items() if k not in ("decoded","index_record")} for x in captures]},allow_nan=False))


def replay_geometry(archive,out):
    """Offline replay of exact archived geometry and snow component; no new requests."""
    import zipfile
    expected="3a5bd203ae6ee671bfcb61e5f90888b0773718f9bbb3af779b45989555325571"
    if archive.stat().st_size!=1676067 or digest(archive.read_bytes())!=expected:
        raise ValueError("original geometry archive mismatch")
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise ValueError("archive CRC")
        pins={"CLAT.grib2":"51bc9c78be0753bea754a1a6e3619fa2fa20cc5d1c4aff36302d96b1c9775eac",
              "CLON.grib2":"e90e14f9f671be734dbc3794f12958cd80edc3cb09f7c6e1da4c09ecdb7401fd",
              "ICON-EU-1-SNOW_GSP.grib2":ICON_FIRST_SHA}
        data={name:z.read(name) for name in pins}
        if any(digest(data[name])!=value for name,value in pins.items()):
            raise ValueError("original field mismatch")
    snow=data["ICON-EU-1-SNOW_GSP.grib2"]
    grid=icon_grid_key(snow)
    indices=nearest_indices(decode_coords(data["CLAT.grib2"],"CLAT",grid),
                            decode_coords(data["CLON.grib2"],"CLON",grid))
    witness={"masella":477424,"la_molina":477765,"font_romeu":477428,"les_angles":477429}
    if {k:v["index"] for k,v in indices.items()}!=witness:
        raise ValueError("independent native cell witness mismatch")
    component=decode_field(snow,"ICON-EU","SNOW_GSP",1,grid,indices)
    report={"schema":"icon-native-geometry-replay/1","original_artifact":17371091842,
            "original_zip_sha256":expected,"field_sha256":pins,"grid_uuid":ICON_UUID,
            "grid_cells":ICON_CELLS,"indices_zero_based":indices,"snow_gsp":component,
            "total_snow_status":"UNKNOWN_MISSING_SNOW_CON","skill_verified":False,
            "operational":False}
    out.mkdir(parents=True,exist_ok=False)
    (out/"geometry-replay.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("Native grid and original stratiform snowfall component replay PASS; total UNKNOWN")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--first",type=Path)
    p.add_argument("--replay-geometry",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--icon-first",type=Path)
    a=p.parse_args()
    if a.replay_geometry:
        replay_geometry(a.replay_geometry,a.out)
    elif a.first and a.icon_first:
        run(a.first,a.out,a.icon_first)
    else:
        p.error('explicit original inputs required')
