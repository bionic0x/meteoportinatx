"""Frozen-cycle AROME native solid precipitation; no depth or skill promotion."""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from arome_native_snow_probe import CYCLE, ROOT, POINTS

INIT=datetime.fromisoformat(CYCLE.replace("Z","+00:00"))
FIRST_SHA="86d5770b5851db2527ec77c81bdab013c6d415edf6537756758895ea6ca6936e"
MAX_LEAD=51
LIMIT=64*1024*1024
BUDGET=1400*1024*1024
IDENTITY=(0,1,66)


def url(lead):
    if type(lead) is not int or not 1<=lead<=MAX_LEAD:
        raise ValueError("outside frozen horizon")
    return ROOT+f"{CYCLE}/arome/001/SP2/arome__001__SP2__{lead:02d}H__{CYCLE}.grib2"


def finite(v):
    return type(v) in (int,float) and math.isfinite(v)


def validate(meta,lead):
    valid=INIT+timedelta(hours=lead)
    if (meta["centre"]!="lfpw" or meta["dataDate"]!=int(INIT.strftime("%Y%m%d"))
            or meta["dataTime"]!=int(INIT.strftime("%H%M"))
            or meta["validityDate"]!=int(valid.strftime("%Y%m%d"))
            or meta["validityTime"]!=int(valid.strftime("%H%M"))
            or meta["stepType"]!="accum" or meta["stepUnits"]!=1
            or meta["startStep"]!=0 or meta["endStep"]!=lead
            or tuple(meta[k] for k in ("discipline","parameterCategory","parameterNumber"))!=IDENTITY
            or meta["shortName"]!="tsnowp" or meta["typeOfLevel"]!="surface" or meta["level"]!=0
            or meta["units"].replace(" ","") not in ("kgm**-2","kgm-2","kg/m^2","kgm^-2")
            or meta["gridType"]!="regular_ll"
            or any(abs(meta[k]-.01)>1e-8 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees"))):
        raise ValueError("incompatible native field or accumulation support")


def envelope(raw):
    cursor=0
    count=0
    while cursor<len(raw):
        if len(raw)-cursor<20 or raw[cursor:cursor+4]!=b"GRIB" or raw[cursor+7]!=2:
            raise ValueError("invalid GRIB2 envelope")
        n=int.from_bytes(raw[cursor+8:cursor+16],"big")
        if n<20 or cursor+n>len(raw) or raw[cursor+n-4:cursor+n]!=b"7777":
            raise ValueError("truncated GRIB2 envelope")
        count+=1
        cursor+=n
    if not count:
        raise ValueError("empty GRIB2")
    return count


def decode(raw,lead):
    import eccodes as e
    count=envelope(raw)
    keys=("centre","dataDate","dataTime","validityDate","validityTime","stepType","stepUnits",
          "startStep","endStep","shortName","typeOfLevel","level","units","gridType",
          "iDirectionIncrementInDegrees","jDirectionIncrementInDegrees","discipline","parameterCategory","parameterNumber")
    rows=[]
    cursor=0
    while cursor<len(raw):
        n=int.from_bytes(raw[cursor+8:cursor+16],"big")
        msg=raw[cursor:cursor+n]
        cursor+=n
        gid=e.codes_new_from_message(msg)
        try:
            if e.codes_get(gid,"shortName")!="tsnowp":
                continue
            meta={k:e.codes_get(gid,k) for k in keys}
            validate(meta,lead)
            samples={}
            for name,(lat,lon) in POINTS.items():
                pt=e.codes_grib_find_nearest(gid,lat,lon)[0]
                v=float(pt["value"])
                x=float(pt["lat"]); y=(float(pt["lon"])+180)%360-180
                if not finite(v) or not 0<=v<1e6 or abs(x-lat)>.011 or abs(y-lon)>.011:
                    raise ValueError("invalid value or cell")
                samples[name]={"target":[lat,lon],"cell":[round(x,6),round(y,6)],"accum_kg_m2":v}
            rows.append({"metadata":meta,"samples":samples,"field_sha256":sha256(msg).hexdigest()})
        finally:
            e.codes_release(gid)
    if len(rows)!=1:
        raise ValueError("missing or duplicate NEIGE field")
    return {"grib_messages":count,**rows[0]}


def reconstruct(records):
    """Only adjacent verified endpoints on the same cell; no interpolation or clipping."""
    leads={}
    for row in records:
        if row.get("state")!="VERIFIED":
            continue
        lead=row["lead"]
        if lead in leads or type(lead) is not int or not 1<=lead<=MAX_LEAD:
            raise ValueError("duplicate or invalid lead")
        validate(row["metadata"],lead)
        leads[lead]=row
    result={}
    for name in POINTS:
        intervals=[]
        for lead in range(1,MAX_LEAD+1):
            curr=leads.get(lead,{}).get("samples",{}).get(name)
            prev=leads.get(lead-1,{}).get("samples",{}).get(name)
            row={"lead":lead,"start_utc":(INIT+timedelta(hours=lead-1)).isoformat(),
                 "end_utc":(INIT+timedelta(hours=lead)).isoformat(),"kg_m2":None,"state":"UNKNOWN"}
            if curr is None or (lead>1 and prev is None):
                row["reason"]="MISSING_ADJACENT_ENDPOINT"
            elif lead>1 and curr["cell"]!=prev["cell"]:
                row["reason"]="NATIVE_CELL_CHANGED"
            else:
                value=curr["accum_kg_m2"]
                prior=0.0 if lead==1 else prev["accum_kg_m2"]
                if not finite(value) or not finite(prior) or min(value,prior)<0:
                    row["reason"]="INVALID_MASS"
                elif value<prior:
                    row["reason"]="NEGATIVE_INCREMENT"
                else:
                    row.update(state="VERIFIED",kg_m2=value-prior,cell=curr["cell"],
                               baseline="ACCUMULATION_START_ZERO" if lead==1 else "PREVIOUS_NATIVE_ENDPOINT")
            intervals.append(row)
        complete=all(row["state"]=="VERIFIED" for row in intervals)
        known=[row["kg_m2"] for row in intervals if row["state"]=="VERIFIED"]
        total=math.fsum(known) if complete else None
        final=leads.get(MAX_LEAD,{}).get("samples",{}).get(name,{}).get("accum_kg_m2")
        residual=total-final if complete else None
        result[name]={"valid_hours":len(known),"expected_hours":MAX_LEAD,
                      "total_0_51_kg_m2":total,"mass_residual_kg_m2":residual,
                      "conservation_verified":complete and abs(residual)<=1e-8*max(1.0,abs(final)),
                      "intervals":intervals}
    return result


def compare_common(native, other, model):
    """Compare only water-equivalent mass on identical requested point/time/cycle support.
    Other records require explicit provenance and normalized units; no depth conversion.
    Different native grids remain a representativeness limitation, not observation skill.
    """
    if model not in ("IFS","ICON-EU"):
        raise ValueError("unknown comparator")
    index={}
    for row in other:
        if (row.get("model")!=model or row.get("cycle")!=CYCLE
                or row.get("unit")!="kg m-2" or row.get("support")!="hourly_solid_precipitation"
                or not isinstance(row.get("source_sha256"),str) or len(row["source_sha256"])!=64
                or any(c not in "0123456789abcdef" for c in row["source_sha256"])):
            continue
        name=row.get("point")
        if name not in POINTS or row.get("target")!=list(POINTS[name]):
            continue
        k=(name,row.get("start_utc"),row.get("end_utc"))
        if k in index:
            raise ValueError("duplicate comparator interval")
        if finite(row.get("value")) and row["value"]>=0:
            index[k]=row
    pairs=[]
    for name,doc in native.items():
        for row in doc["intervals"]:
            k=(name,row["start_utc"],row["end_utc"])
            if row["state"]=="VERIFIED" and k in index:
                obs=index[k]
                pairs.append({"point":name,"start_utc":row["start_utc"],"end_utc":row["end_utc"],
                              "arome_kg_m2":row["kg_m2"],"other_kg_m2":obs["value"],
                              "other_source_sha256":obs["source_sha256"]})
    return {"model":model,"common_intervals":len(pairs),"pairs":pairs,
            "state":"COMPARABLE_SUPPORT" if pairs else "UNKNOWN_NO_COMMON_NATIVE_MASS",
            "mean_difference_kg_m2":math.fsum(p["arome_kg_m2"]-p["other_kg_m2"] for p in pairs)/len(pairs) if pairs else None,
            "skill_verified":False}


def fetch(source,limit):
    with urlopen(Request(source,headers={"User-Agent":"MeteoPortinatx AROME bounded native series/1"}),timeout=90) as r:
        if r.geturl()!=source:
            raise ValueError("unexpected redirect")
        if int(r.headers.get("Content-Length",0))>limit:
            raise ValueError("byte budget exceeded")
        raw=r.read(limit+1)
    if not raw or len(raw)>limit:
        raise ValueError("invalid response size")
    return raw


def run(first,out,last=MAX_LEAD,getter=fetch,sleep=time.sleep):
    out.mkdir(parents=True,exist_ok=False)
    raw=first.read_bytes()
    if sha256(raw).hexdigest()!=FIRST_SHA:
        raise ValueError("first hour original SHA mismatch: "+sha256(raw).hexdigest())
    records=[]; used=0; requests=0; stop=None
    for lead in range(1,last+1):
        row={"lead":lead,"url":url(lead),"state":"UNKNOWN",
             "retrieved_at":datetime.now(timezone.utc).isoformat()}
        records.append(row)
        try:
            if lead==1:
                raw=first.read_bytes()
                if sha256(raw).hexdigest()!=FIRST_SHA:
                    raise ValueError("first hour original SHA mismatch")
                row["origin"]="ARCHIVED_ORIGINAL_17369355321"
            else:
                remaining=BUDGET-used
                if remaining<1:
                    stop="BYTE_BUDGET";break
                sleep(2)
                requests+=1
                raw=getter(url(lead),min(LIMIT,remaining))
                row["origin"]="RETROSPECTIVE_PUBLIC_CAPTURE"
            if not raw or len(raw)>min(LIMIT,BUDGET-used):
                raise ValueError("response exceeds budget")
            used+=len(raw)
            (out/f"SP2-{lead:02d}.grib2").write_bytes(raw)
            row.update(bytes=len(raw),sha256=sha256(raw).hexdigest())
            row.update(decode(raw,lead),state="VERIFIED")
        except HTTPError as exc:
            row.update(http_status=exc.code,error=type(exc).__name__)
            if exc.code==429:
                stop="HTTP_429";break
        except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:
            row["error"]=type(exc).__name__
        # Persist an incremental receipt even if the runner is interrupted.
        (out/"capture-receipt.json").write_text(json.dumps(records,indent=2,allow_nan=False)+"\n")
    (out/"capture-receipt.json").write_text(json.dumps(records,indent=2,allow_nan=False)+"\n")
    reconstructed=reconstruct(records)
    report={"schema":"arome-native-snow-series/1","cycle":CYCLE,"retrospective":True,"operational":False,
            "licence":"Météo-France, Licence Ouverte 2.0","requests":requests,"received_bytes":used,
            "byte_budget":BUDGET,"requested_last_lead":last,"expected_leads":MAX_LEAD,
            "verified_endpoints":sum(r["state"]=="VERIFIED" for r in records),"stop_reason":stop,
            "points":reconstructed,"comparison":[compare_common(reconstructed,[],m) for m in ("IFS","ICON-EU")],
            "snow_depth_cm":None,"skill_verified":False}
    report["state"]="COMPLETE" if all(p["conservation_verified"] for p in reconstructed.values()) else "DEGRADED" if any(p["valid_hours"] for p in reconstructed.values()) else "UNKNOWN"
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("points","comparison")}|{"points":{k:{a:b for a,b in v.items() if a!="intervals"} for k,v in reconstructed.items()}},allow_nan=False))
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--first",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--last-lead",type=int,choices=range(1,MAX_LEAD+1),default=MAX_LEAD)
    a=p.parse_args()
    run(a.first,a.out,a.last_lead)
