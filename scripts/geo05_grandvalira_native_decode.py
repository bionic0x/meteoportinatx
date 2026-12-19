#!/usr/bin/env python3
"""Read frozen native IFS GRIB2 fields with ecCodes; no operational use."""
import argparse
import hashlib
import json
import math
import zipfile
from pathlib import Path

SHA="a4164710272131e531a1e8360e38313b8f7f779b280638b5a5b631fb436601be"
PARTITION_SHA="a96473d6212a3c85738de48c2e053f052f74f4c5111739a06ac8a31243e7ca21"
PARAMS={"strd":175,"ssrd":169,"skt":235,"asn":32,"sd":141,"rsn":33}
POINTS=((42.5,1.5,"1064-40"),(42.5,1.75,"1064-41"))


def sha(b):
    return hashlib.sha256(b).hexdigest()


def interval_flux(a,b,start_a,start_b,end_a,end_b):
    if (start_a,start_b,end_a,end_b)!=(0,0,9,12):
        raise ValueError("Unverified accumulation bounds")
    if not all(math.isfinite(x) for x in (a,b)) or a<0 or b<a:
        raise ValueError("Invalid accumulated radiation")
    return (b-a)/((end_b-end_a)*3600)


def decode(raw,param,step):
    import eccodes as ec
    gid=ec.codes_new_from_message(raw)
    try:
        g=lambda k:ec.codes_get(gid,k)
        keys=("edition","paramId","shortName","units","dataDate","dataTime",
              "validityDate","validityTime","stepType","startStep","endStep",
              "stepUnits","gridType","Ni","Nj","iDirectionIncrementInDegrees",
              "jDirectionIncrementInDegrees","typeOfLevel")
        meta={k:g(k) for k in keys}
        if (meta["edition"],meta["paramId"],meta["dataDate"],meta["dataTime"],
            meta["validityDate"],meta["validityTime"],meta["endStep"],
            meta["stepUnits"],meta["gridType"],meta["Ni"],meta["Nj"],meta["typeOfLevel"])!=(
                2,PARAMS[param],20261218,600,20261218,(6+step)*100,step,1,"regular_ll",1440,721,"surface"):
            raise ValueError("Unexpected GRIB identity")
        if any(abs(meta[k]-.25)>1e-10 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees")):
            raise ValueError("Unexpected resolution")
        if param in ("strd","ssrd"):
            if meta["stepType"]!="accum" or meta["startStep"]!=0 or meta["units"] not in ("J m**-2","J m-2","J/m^2"):
                raise ValueError("Invalid radiation accumulation")
            meta["typeOfStatisticalProcessing"]=g("typeOfStatisticalProcessing")
            if meta["typeOfStatisticalProcessing"]!=1:
                raise ValueError("Not accumulation")
        elif meta["stepType"]!="instant" or meta["startStep"]!=step:
            raise ValueError("Not instantaneous")
        points={}
        for lat,lon,cell in POINTS:
            p=ec.codes_grib_find_nearest(gid,lat,lon)[0]
            value=float(p["value"])
            if abs(p["lat"]-lat)>1e-6 or abs(p["lon"]-lon)>1e-6 or not math.isfinite(value) or value==g("missingValue"):
                raise ValueError("Missing or mismatched native point")
            points[cell]=value
        return meta,points
    finally:
        ec.codes_release(gid)


def run(archive,partition):
    import eccodes as ec
    if sha(archive.read_bytes())!=SHA or sha(partition.read_bytes())!=PARTITION_SHA:
        raise ValueError("Frozen archive SHA-256 mismatch")
    with zipfile.ZipFile(archive) as z,zipfile.ZipFile(partition) as pz:
        if z.testzip() is not None or pz.testzip() is not None:
            raise ValueError("CRC mismatch")
        rec=json.loads(z.read("receipt.json"))
        prec=json.loads(pz.read("receipt.json"))
        out={"schema":"geo05-grandvalira-native-decode/1","operational":False,
             "source_sha256":{"ifs":SHA,"partition":PARTITION_SHA},
             "decoder":ec.codes_get_api_version(),"cycle_utc":"2026-12-18T06:00:00Z",
             "interval_utc":["2026-12-18T15:00:00Z","2026-12-18T18:00:00Z"],
             "metadata":{},"points":{cell:{"lat":lat,"lon":lon,"steps":{}} for lat,lon,cell in POINTS},
             "actual_snow_state":None,"actual_melt":None}
        for step in (9,12):
            idx=rec["fields"][str(step)]
            if sha(z.read(f"step{step}.index"))!=idx["index_sha256"]:
                raise ValueError("Index digest mismatch")
            for param in PARAMS:
                f=idx["fields"][param]
                raw=z.read(f["file"])
                if sha(raw)!=f["sha256"]:
                    raise ValueError("GRIB digest mismatch")
                meta,vals=decode(raw,param,step)
                out["metadata"][f"{step}:{param}"]={**meta,"sha256":f["sha256"]}
                for cell,v in vals.items():
                    out["points"][cell]["steps"].setdefault(str(step),{})[param]=v
        for lat,lon,cell in POINTS:
            q=out["points"][cell]
            a,b=q["steps"]["9"],q["steps"]["12"]
            q["interval_mean_w_m2"]={k:interval_flux(a[k],b[k],0,0,9,12) for k in ("strd","ssrd")}
            q["endpoint_skt_c"]=[a["skt"]-273.15,b["skt"]-273.15]
            for v in (a,b):
                if not 0<=v["asn"]<=1 or not 0<=v["sd"] or not 0<=v["rsn"]<=1000 or not 180<=v["skt"]<=330:
                    raise ValueError("Invalid surface state")
            pr=prec["models"]["ecmwf_ifs025"]["cells"][cell.replace("-",":")]
            raw=pz.read(f"ecmwf_ifs025-{cell}.json")
            if sha(raw)!=pr["response_sha256"]:
                raise ValueError("Partition digest mismatch")
            row=json.loads(raw)
            if (row["latitude"],row["longitude"],row["utc_offset_seconds"])!=(lat,lon,0):
                raise ValueError("Partition grid mismatch")
            h=row["hourly"]
            labels=[f"2026-12-18T{hour:02}:00" for hour in (16,17,18)]
            if len(h["time"])!=len(set(h["time"])):
                raise ValueError("Duplicate times")
            if row["hourly_units"]["shortwave_radiation"] not in ("W/m²","W/m2"):
                raise ValueError("Invalid GHI units")
            vals=[h["shortwave_radiation"][h["time"].index(t)] for t in labels]
            if not all(type(v) in (float,int) and math.isfinite(v) and v>=0 for v in vals):
                raise ValueError("Invalid GHI")
            q["provider_ghi_mean_w_m2"]=sum(vals)/3
            q["native_minus_provider_ghi_w_m2"]=q["interval_mean_w_m2"]["ssrd"]-q["provider_ghi_mean_w_m2"]
        return out


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("archive","partition","out"):
        p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args()
    d=run(a.archive,a.partition)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print(json.dumps(d["points"]))
