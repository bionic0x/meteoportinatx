"""Bounded public static-catalogue connectivity probe, not a field acquisition."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT = "https://thredds.socib.es/thredds/catalog/operational_models/oceanographical/"
TARGETS = {"wmop": ROOT+"hydrodynamics/wmop_surface/catalog.xml",
           "sapo": ROOT+"wave/sapo_pitiuses/catalog.xml"}
MAX_BYTES = 1024*1024
NS = "{http://www.unidata.ucar.edu/namespaces/thredds/InvCatalog/v1.0}"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def canonical(row):
    return json.dumps(row,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def parse(raw):
    if len(raw)>MAX_BYTES or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("unacceptable metadata")
    root=ET.fromstring(raw)
    if root.tag != NS+"catalog":
        raise ValueError("not a THREDDS catalogue")
    return {"catalog_refs":sum(1 for _ in root.iter(NS+"catalogRef")),
            "datasets":sum(1 for _ in root.iter(NS+"dataset"))}

def run(out):
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":"socib-static-connectivity/1","streams":{},"request_budget":2,
            "data_access":"NOT_ATTEMPTED","native_monthly_validated":False,"operational":False,"ledger_eligible":False}
    opener=urllib.request.build_opener(NoRedirect())
    for name,url in TARGETS.items():
        row={"url":url,"started_at":now(),"status":"UNKNOWN"}
        report["streams"][name]=row
        try:
            request=urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx metadata connectivity/1"})
            with opener.open(request,timeout=20) as response:
                row["http_status"]=response.status
                if response.status!=200 or response.geturl()!=url:
                    raise ValueError("unexpected response")
                raw=response.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:
                raise ValueError("metadata cap")
            (out/(name+".xml")).write_bytes(raw)
            row.update(bytes=len(raw),sha256=digest(raw))
            row.update(parse(raw),status="STATIC_CATALOGUE_REACHABLE")
        except urllib.error.HTTPError as exc:
            row.update(reason="HTTP_ERROR",http_status=exc.code)
        except (OSError,ValueError,ET.ParseError) as exc:
            row["reason"]=type(exc).__name__
        finally:
            row["finished_at"]=now()
    report["gate"]="STATIC_METADATA_ONLY" if all(r["status"]=="STATIC_CATALOGUE_REACHABLE" for r in report["streams"].values()) else "UNKNOWN"
    report["sha256_receipt"]=digest(canonical(report))
    (out/"receipt.json").write_bytes(canonical(report)+b"\n")
    print(json.dumps(report,sort_keys=True))
    return 0 if report["gate"]=="STATIC_METADATA_ONLY" else 2

def self_test():
    assert parse(b'<catalog xmlns="http://www.unidata.ucar.edu/namespaces/thredds/InvCatalog/v1.0"><dataset/></catalog>')=={"catalog_refs":0,"datasets":1}
    for bad in (b"<html/>",b"<!DOCTYPE x><x/>",b"x"*(MAX_BYTES+1)):
        try:parse(bad)
        except (ValueError,ET.ParseError):continue
        raise AssertionError("invalid catalogue admitted")
    assert len(TARGETS)==2 and all(u.endswith("/catalog.xml") for u in TARGETS.values())

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    modes=p.add_mutually_exclusive_group(required=True)
    modes.add_argument("--out",type=Path);modes.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test:self_test()
    else:raise SystemExit(run(a.out))
