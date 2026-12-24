"""ALICE18 bounded public meteorological observations, not certified rainfall."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import build_opener, Request
from urllib.error import HTTPError
import xml.etree.ElementTree as ET
from alice_public_witness import NoRedirect

IEM="https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?"+urlencode(
    [("station","LEIB")]+[("data",v) for v in ("drct","sknt","alti","mslp","metar")]+
    list({"year1":2025,"month1":10,"day1":9,"year2":2025,"month2":10,"day2":16,
          "tz":"Etc/UTC","format":"onlycomma","latlon":"no","elev":"no","missing":"M",
          "trace":"T","direct":"no"}.items())+[("report_type",3),("report_type",4)])
BASE="https://thredds.socib.es/thredds/catalog/mooring/barometer/"
TARGETS={"leib":IEM,"baro010":BASE+"station_santantoni-scb_baro010/catalog.xml",
         "baro004":BASE+"station_santantoni-pib_baro004/catalog.xml"}
CAP=4*1024**2


def run(target,out):
    r={"schema":"alice18-public-meteo/1","target":target,"state":"UNKNOWN",
       "attempts":1,"operational":False,"physical_validation":False,"ledger_eligible":False}
    url=TARGETS[target]
    try:
        with build_opener(NoRedirect()).open(Request(url,headers={
                "User-Agent":"MeteoPortinatx-ALICE18/0.8","Accept-Encoding":"identity"}),timeout=60) as res:
            r["http_status"]=res.status
            if res.status!=200 or res.headers.get("Content-Encoding","identity")!="identity":
                raise ValueError("unexpected response")
            declared=res.headers.get("Content-Length")
            if declared is not None and not 0<int(declared)<=CAP:
                raise ValueError("declared cap")
            raw=res.read(CAP+1)
            if not raw or len(raw)>CAP or (declared is not None and len(raw)!=int(declared)):
                raise ValueError("incomplete or oversized")
        name=target+(".csv" if target=="leib" else ".xml")
        if target=="leib":
            lines=[s for s in raw.decode("utf-8-sig").splitlines() if s and not s.startswith("#")]
            rows=list(csv.DictReader(lines))
            if not rows or any(x.get("station")!="LEIB" or not x.get("valid") for x in rows):
                raise ValueError("station/time identity")
            r["records"]=len(rows)
            r["state"]="OBSERVATIONS_RECEIVED_QC_PENDING"
        else:
            root=ET.fromstring(raw)
            r["catalogue_entries"]=[{"name":e.get("name"),"urlPath":e.get("urlPath"),
                "href":e.get("{http://www.w3.org/1999/xlink}href")} for e in root.iter()
                if e.tag.rsplit("}",1)[-1] in ("dataset","catalogRef")][:100]
            r["state"]="CATALOGUE_RECEIVED_EVENT_COVERAGE_PENDING"
        (out/name).write_bytes(raw)
        r["file"]={"name":name,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
    except HTTPError as exc:
        r.update(http_status=exc.code,error_type="HTTPError")
    except Exception as exc:
        r["error_type"]=type(exc).__name__
    return r


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target",choices=TARGETS,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--execute",action="store_true")
    a=p.parse_args()
    if not a.execute:
        return 0
    a.out.mkdir(parents=True,exist_ok=False)
    r=run(a.target,a.out)
    (a.out/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
    print(r["state"])
    return int(r["state"]!="OBSERVATIONS_RECEIVED_QC_PENDING")


if __name__=="__main__":
    raise SystemExit(main())
