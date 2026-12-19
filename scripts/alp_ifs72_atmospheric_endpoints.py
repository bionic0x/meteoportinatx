"""Frozen-cycle atmospheric endpoints for the IFS72 radiative sensitivity."""
import argparse
import http.client
import json
import math
import time
from pathlib import Path

from alp_ifs_native_decode import POINT, KEYS, sha
from alp_ifs72_selective_mirror import prefix, request, verify_anchor, StopAcquisition
from geo05_grandvalira_ifs_fields import read_index, read_field, select

# SHA-256 of exact index bytes independently verified in the three radiation archives.
INDEX_SHA = {
    3: "c454f86ae88e87945418226dde4940da11e917654438956c1677925cad577017",
    6: "25d123495ecb019caba4e2be5a2af89f0a528d03eeeac9575bcc5ac0a873a00d",
    9: "608b71eccbf797bc6b782c3d29c7fc77eb6251a7a01397db24dab58c9affe337",
    12: "17853ed6103309fa3c8d9e4d5f2b40825aca7221e0c5077ccb681eb6e17173ff",
    15: "e2596b9e03b03786a61ec0cc0bacc9e171672b98234df50a6b7b0cdc12ca5559",
    18: "89ec4194ae1a88c63a0aed4dc93006359983a764d86191caaeea138457923458",
    21: "8427cc7abdeddf72920817bb071ec07aea9c2f5e362d7708a44750f1ab775dff",
    24: "b9e8469d4d3c0b6c6e6670dd1c21bcd3d8476885893ed4d8ec59dc2c0a1cc413",
    27: "7e70e53398be990755eee48464d8306b8d36acd63a02c7244aa256da1a5ff88e",
    30: "f5c0c37187487fe476d9afba0c7e75bb3a0f102778d5e83fe792c51a89fe2ebc",
    33: "db40fd649b17769b3c05ea3e8c69db12d6d83451224f95255ad30989210f90f4",
    36: "092238e8b4919ef831569135398e22a7ffd77736f47f4a148d0af3fa02dd9639",
    39: "51e9e8ce8961c1042cf71cabec57f9efdf549fc0b39a1222598601a7ee45acfd",
    42: "5f64609dd8f052d1c402fe8cb1d00eb23d59c1a7f20eca16f41703cbccb6b37f",
    45: "63fe1805e2e4e3ca8f4f0c1b393ee02ebb3bd600125e770f9728b5d8d22725db",
    48: "877683093913727ceb1396e39d497406f402c5d87f24c151173a77b8c520aa29",
    51: "7688a41f4619308f7e76085170b32514834635f2086f0ff400e27c03dee2660e",
    54: "1f81e6e39d3a57c339a618fd04d0defdeced8142bad7d6b9f85d75b83f900bd8",
    57: "6063555f691fa2649e3632949515620a636fd18acf0cdf3b24f675eced549d54",
    60: "8c8e9ec78dabed214f4f51196ea695b0bbeec01cdd9c1e46fa875ef6fd792be6",
    63: "688f793e0585c6ed9a29ea180f970be5a4f5e09ba2e38db27bb94bb92a219d2d",
    66: "9c2a434fcc0bec20dddf1f836df50f50cd7b74b3c7cb4f1875cf8d2e5030a889",
    69: "ecae01bd874c4da4296905acf844fda7e56633c62b10d693fedf062275a91a9f",
    72: "537717be0acde22fb3508cb7e2613a58fb957ea3d687479d4e420ec85cdd7e4b",
}
LEADS = tuple(range(0,73,3))
CELL = [42.5,2.]
PARAMS = {"2t":(167,"K","heightAboveGround",2,193.15,323.15),
          "2d":(168,"K","heightAboveGround",2,173.15,323.15),
          "sp":(134,"Pa","surface",0,30000,110000),
          "10u":(165,"ms**-1","heightAboveGround",10,-100,100),
          "10v":(166,"ms**-1","heightAboveGround",10,-100,100)}
BUDGET = 72*1024*1024
DEADLINE_SECONDS = 1500


def validate(meta,param,lead):
    code,units,leveltype,level,_,_=PARAMS[param]
    if (meta["shortName"]!=param or meta["paramId"]!=code or meta["centre"]!="ecmf"
            or meta["dataDate"]!=20261218 or meta["dataTime"]!=600
            or meta["typeOfLevel"]!=leveltype or meta["level"]!=level
            or meta["stepType"]!="instant" or meta["stepUnits"]!=1
            or meta["startStep"]!=lead or meta["endStep"]!=lead
            or meta["units"].replace(" ","")!=units):
        raise ValueError("native atmospheric identity mismatch")


def decode(raw,param,lead):
    import eccodes as ec
    gid=ec.codes_new_from_message(raw)
    try:
        meta={k:ec.codes_get(gid,k) for k in (*KEYS,"level")}
        validate(meta,param,lead)
        p=ec.codes_grib_find_nearest(gid,*POINT)[0]
        cell=[float(p["lat"]),float(p["lon"])]
        value=float(p["value"])
        lo,hi=PARAMS[param][-2:]
        if (cell!=CELL or not math.isfinite(p["distance"]) or p["distance"]>25
                or not math.isfinite(value) or not lo<=value<=hi):
            raise ValueError("invalid native atmospheric sample")
        return {"metadata":meta,"value":value,"native_cell":cell,"distance_km":float(p["distance"]),
                "sha256":sha(raw)}
    finally:
        ec.codes_release(gid)


def endpoint(fields):
    if set(fields)!=set(PARAMS) or any(v.get("status")!="DECODED" for v in fields.values()):
        return None
    d={k:v["decoded"] for k,v in fields.items()}
    if any(v["native_cell"]!=CELL for v in d.values()):
        raise ValueError("mixed native cells")
    x={k:v["value"] for k,v in d.items()}
    wind=math.hypot(x["10u"],x["10v"])
    if x["2d"]>x["2t"] or wind>100:
        raise ValueError("unsupported endpoint state")
    return {"air_c":x["2t"]-273.15,"dewpoint_c":x["2d"]-273.15,
            "pressure_hpa":x["sp"]/100,"u10_ms":x["10u"],"v10_ms":x["10v"],"wind_ms":wind,
            "native_cell":CELL,"temporal_support":"instantaneous_endpoint",
            "source_sha256":{k:v["sha256"] for k,v in d.items()}}


def run(out):
    out.mkdir(parents=True,exist_ok=True)
    receipt={"schema":"alp-ifs72-atmospheric-endpoints/1","cycle_utc":"2026-12-18T06:00:00Z",
             "operational":False,"retrospective":True,"native_cell":CELL,
             "expected_endpoints":25,"expected_fields":125,"expected_intervals":24,
             "anchor":{},"leads":{},"grib_bytes":0}
    deadline=time.monotonic()+DEADLINE_SECONDS
    stopped=False
    try:
        receipt["grib_bytes"]+=verify_anchor("ecmwf",out,receipt["anchor"])
    except (OSError,ValueError,RuntimeError,KeyError,http.client.HTTPException) as exc:
        receipt["anchor"].update(status="UNVERIFIED",error_type=type(exc).__name__)
        stopped=True
    for lead in LEADS:
        e={"fields":{k:{"status":"UNKNOWN"} for k in PARAMS}}
        receipt["leads"][str(lead)]=e
        if stopped or time.monotonic()>=deadline:
            e["status"]="NOT_REQUESTED_AFTER_STOP"
            continue
        base=prefix("ecmwf",lead)
        try:
            idx=request(read_index,(base+".index",),e.setdefault("index_attempts",[]))
            digest=sha(idx)
            if lead in INDEX_SHA and digest!=INDEX_SHA[lead]:
                raise ValueError("archived index differs")
            e.update(index_sha256=digest,index_previously_pinned=lead in INDEX_SHA)
            (out/f"step{lead}.index").write_bytes(idx)
        except StopAcquisition as exc:
            e.update(status="STOPPED",reason=str(exc))
            stopped=True
            continue
        except (OSError,ValueError,KeyError,http.client.HTTPException) as exc:
            e.update(status="INDEX_UNKNOWN",error_type=type(exc).__name__)
            continue
        for param,item in e["fields"].items():
            if stopped or time.monotonic()>=deadline:
                item["status"]="NOT_REQUESTED_AFTER_STOP"
                continue
            try:
                match=select(idx,lead,param)
                if match is None:
                    item["status"]="NOT_IN_INDEX"
                    continue
                length=match["_length"]
                if receipt["grib_bytes"]+length>BUDGET:
                    item["status"]="BYTE_BUDGET_EXCEEDED"
                    stopped=True
                    continue
                raw,header=request(read_field,(base+".grib2",match["_offset"],length),item.setdefault("attempts",[]))
                receipt["grib_bytes"]+=len(raw)
                path=out/f"step{lead}-{param}.grib2"
                path.write_bytes(raw)
                item.update(file=path.name,bytes=len(raw),sha256=sha(raw),index_record=match,content_range=header)
                item.update(decoded=decode(raw,param,lead),status="DECODED")
            except StopAcquisition as exc:
                item.update(status="STOPPED",reason=str(exc))
                stopped=True
            except (OSError,ValueError,RuntimeError,KeyError,http.client.HTTPException) as exc:
                item.update(error_type=type(exc).__name__,reason=str(exc))
        try:
            e["endpoint"]=endpoint(e["fields"])
        except ValueError as exc:
            e.update(endpoint=None,endpoint_error=str(exc))
    known={int(k) for k,e in receipt["leads"].items() if e.get("endpoint") is not None}
    receipt.update(decoded_fields=sum(v["status"]=="DECODED" for e in receipt["leads"].values() for v in e["fields"].values()),
                   complete_endpoints=len(known),
                   paired_endpoint_intervals=sum(h-3 in known and h in known for h in LEADS[1:]),
                   missing_endpoints=[h for h in LEADS if h not in known])
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:receipt[k] for k in ("decoded_fields","expected_fields","complete_endpoints","expected_endpoints","paired_endpoint_intervals","expected_intervals","missing_endpoints","grib_bytes")}))
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(p.parse_args().out)
