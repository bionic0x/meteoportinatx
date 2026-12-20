"""One-shot recovery of 21 missing IFS fields, exact archived cycle only."""
import argparse
import http.client
import json
import time
from pathlib import Path
from urllib.error import HTTPError, URLError

from alp_ifs_native_decode import decode, sha
from geo05_grandvalira_ifs_fields import ROOT, select, read_index, read_field

AWS = ROOT.replace("https://data.ecmwf.int/forecasts/", "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com/")
SOURCES = {"aws": AWS, "ecmwf": ROOT}
PLAN = {3: ("ssrd",), 6: ("ssrd",), 15: ("strd","ssrd"), 18: ("strd","ssrd"),
        21: ("strd","ssrd"), 24: ("strd","ssrd"), 33: ("strd","ssrd"),
        36: ("strd","ssrd"), 39: ("strd",), 42: ("strd","ssrd"),
        48: ("strd","ssrd"), 51: ("ssrd",), 54: ("strd",)}
INDEX_SHA = {
    3: "c454f86ae88e87945418226dde4940da11e917654438956c1677925cad577017",
    6: "25d123495ecb019caba4e2be5a2af89f0a528d03eeeac9575bcc5ac0a873a00d",
    21: "8427cc7abdeddf72920817bb071ec07aea9c2f5e362d7708a44750f1ab775dff",
    39: "51e9e8ce8961c1042cf71cabec57f9efdf549fc0b39a1222598601a7ee45acfd",
    51: "7688a41f4619308f7e76085170b32514834635f2086f0ff400e27c03dee2660e",
    54: "1f81e6e39d3a57c339a618fd04d0defdeced8142bad7d6b9f85d75b83f900bd8",
    9: "608b71eccbf797bc6b782c3d29c7fc77eb6251a7a01397db24dab58c9affe337",
}
ANCHOR_SHA = "f9ab43628034cee2c091ce66e9e1eb67e1a843bd1ed96f41079e8d5a4ce02863"
BUDGET = 32 * 1024 * 1024
EXPECTED = sum(map(len, PLAN.values()))
TRANSIENT = {408, 500, 502, 503, 504}

class StopAcquisition(RuntimeError):
    pass

def prefix(source, lead):
    return SOURCES[source]+f"20261218060000-{lead}h-oper-fc"

def retryable(exc):
    if isinstance(exc, HTTPError):
        return exc.code in TRANSIENT
    return isinstance(exc, (URLError, TimeoutError, ConnectionError, http.client.RemoteDisconnected))

def request(fn, args, journal, sleep=time.sleep):
    """Two attempts maximum; never retry or evade a rate limit."""
    for attempt in (1, 2):
        sleep(2 if attempt == 1 else 8)
        try:
            result = fn(*args)
            journal.append({"attempt":attempt,"status":"PASS"})
            return result
        except (OSError, ValueError, http.client.HTTPException) as exc:
            code=getattr(exc,"code",None)
            journal.append({"attempt":attempt,"status":"ERROR","type":type(exc).__name__,"http_status":code})
            if code in (401,403,429):
                raise StopAcquisition("provider access/rate limit") from exc
            if attempt==2 or not retryable(exc):
                raise
    raise AssertionError("unreachable")

def verify_index(raw, lead):
    if lead in INDEX_SHA and sha(raw)!=INDEX_SHA[lead]:
        raise ValueError("frozen index differs")

def verify_anchor(source, out, record):
    base=prefix(source,9)
    idx=request(read_index,(base+".index",),record.setdefault("index_attempts",[]))
    verify_index(idx,9)
    match=select(idx,9,"strd")
    if match is None:
        raise ValueError("anchor not in index")
    raw,header=request(read_field,(base+".grib2",match["_offset"],match["_length"]),record.setdefault("field_attempts",[]))
    if sha(raw)!=ANCHOR_SHA:
        raise ValueError("anchor GRIB differs")
    (out/f"{source}-anchor.index").write_bytes(idx)
    (out/f"{source}-anchor.grib2").write_bytes(raw)
    record.update(status="VERIFIED",index_sha256=sha(idx),field_sha256=sha(raw),bytes=len(raw),content_range=header)
    return len(raw)

def run(out):
    out.mkdir(parents=True,exist_ok=True)
    receipt={"schema":"alp-ifs72-selective-recovery/1","cycle_utc":"2026-12-18T06:00:00Z",
             "operational":False,"retrospective":True,"expected_missing_fields":EXPECTED,
             "sources":{},"leads":{},"grib_bytes":0}
    chosen=None
    stopped=False
    for source in SOURCES:
        record={"status":"UNKNOWN"}
        receipt["sources"][source]=record
        try:
            receipt["grib_bytes"]+=verify_anchor(source,out,record)
            chosen=source
            break
        except StopAcquisition as exc:
            record.update(status="STOPPED",reason=str(exc))
            stopped=True
            break
        except (OSError,ValueError,RuntimeError,KeyError,http.client.HTTPException) as exc:
            record.update(status="UNVERIFIED",error_type=type(exc).__name__)
    receipt["selected_source"]=chosen
    for lead,fields in PLAN.items():
        entry={"fields":{f:{"status":"UNKNOWN"} for f in fields}}
        receipt["leads"][str(lead)]=entry
        if stopped or chosen is None:
            entry["status"]="NOT_REQUESTED"
            continue
        base=prefix(chosen,lead)
        try:
            idx=request(read_index,(base+".index",),entry.setdefault("index_attempts",[]))
            verify_index(idx,lead)
            (out/f"step{lead}.index").write_bytes(idx)
            entry["index_sha256"]=sha(idx)
        except StopAcquisition as exc:
            entry.update(status="STOPPED",reason=str(exc))
            stopped=True
            continue
        except (OSError,ValueError,KeyError,http.client.HTTPException) as exc:
            entry.update(status="UNKNOWN",error_type=type(exc).__name__)
            continue
        for field in fields:
            item=entry["fields"][field]
            if stopped:
                item["status"]="NOT_REQUESTED"
                continue
            try:
                match=select(idx,lead,field)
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
                path=out/f"step{lead}-{field}.grib2"
                path.write_bytes(raw)
                item.update(file=path.name,bytes=len(raw),sha256=sha(raw),content_range=header,index_record=match)
                item.update(status="DECODED",decoded=decode(raw,field,lead))
            except StopAcquisition as exc:
                item.update(status="STOPPED",reason=str(exc))
                stopped=True
            except (OSError,ValueError,RuntimeError,KeyError,http.client.HTTPException) as exc:
                item.update(error_type=type(exc).__name__)
    receipt["recovered_fields"]=sum(f["status"]=="DECODED" for e in receipt["leads"].values() for f in e["fields"].values())
    receipt["missing_fields"]=[{"lead":int(k),"field":f} for k,e in receipt["leads"].items() for f,v in e["fields"].items() if v["status"]!="DECODED"]
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:receipt[k] for k in ("selected_source","expected_missing_fields","recovered_fields","missing_fields","grib_bytes")}))
    return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(p.parse_args().out)
