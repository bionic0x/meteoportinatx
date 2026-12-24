#!/usr/bin/env python3
"""Bounded EnviDat original time-series acquisition from frozen DOI metadata."""
import argparse,csv,io,json,re,subprocess,zipfile
from pathlib import Path
from urllib.request import build_opener,Request
from urllib.parse import urlsplit
from geo_obs_caaml_inventory import OfficialRedirect,allowed
from geo_obs_caaml_structural import ARTIFACT,ZIP_SHA,RECEIPT_SHA
from geo_obs_spatial_operator import canonical,sha

SITES=("wfj","lar","klo","kub")
KINDS=("gnss","meteo","day","prof","obs")
WINDOWS={"2019-03":["2019-03-14","2019-03-18"],"2020-01":["2020-01-27","2020-02-11"]}
META_SHA="b4f0de42b4963af0b5973cd1084803006c907ccfa8d78b2b934a85098d0fb614"

def metadata():
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ARTIFACT}/zip"],capture_output=True,check=True,timeout=120).stdout
    if sha(raw)!=ZIP_SHA:raise ValueError("CAAML ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None:raise ValueError("CRC")
        d=json.loads(z.read("geo-obs-caaml/receipt.json"));h=d.pop("sha256_receipt")
        if h!=RECEIPT_SHA or sha(canonical(d))!=h:raise ValueError("receipt")
        b=z.read("geo-obs-caaml/rain_on_snow-datacite.json")
        if sha(b)!=META_SHA:raise ValueError("DOI metadata")
    return b

def inventory(raw):
    d=json.loads(raw)["data"];assert d["id"]=="10.16904/envidat.186"
    out={}
    for x in d["attributes"]["descriptions"]:
        desc=x["description"]
        m=re.search(r"Size: (\d+) bytes\s+Format: text/csv\s+URL: (https://[^\s]+)",desc)
        if not m:continue
        url=m[2];name=url.rsplit("/",1)[-1]
        if name not in {f"{s}_{k}.csv" for s in SITES for k in KINDS}:continue
        if urlsplit(url).hostname!="www.envidat.ch" or not 0<int(m[1])<=5_000_000 or name in out:raise ValueError("resource metadata")
        out[name]={"url":url,"declared_bytes":int(m[1])}
    return out

def inspect_csv(raw):
    text=raw.decode("utf-8-sig")
    reader=csv.reader(io.StringIO(text),delimiter=";" if text.splitlines()[0].count(";")>text.splitlines()[0].count(",") else ",")
    header=next(reader);n=0;bad=0;sample=[]
    for row in reader:
        n+=1
        if len(row)!=len(header):bad+=1
        if n<=3:sample.append(row)
    return {"columns":header,"records":n,"ragged_rows":bad,"first_rows":sample}

def run(out):
    out.mkdir(exist_ok=False);meta=metadata();(out/"datacite.json").write_bytes(meta)
    opener=build_opener(OfficialRedirect());rows=[]
    for name,v in sorted(inventory(meta).items()):
        row={"name":name,**v,"status":"UNKNOWN"}
        try:
            with opener.open(Request(v["url"],headers={"User-Agent":"MeteoPortinatx research"}),timeout=45) as r:
                if not allowed(r.geturl()):raise ValueError("unapproved host")
                raw=r.read(v["declared_bytes"]+1)
            if len(raw)!=v["declared_bytes"]:raise ValueError("source size differs")
            (out/name).write_bytes(raw);row.update(sha256=sha(raw),bytes=len(raw),**inspect_csv(raw),status="CAPTURED")
        except Exception as exc:row.update(error_type=type(exc).__name__,http_status=getattr(exc,"code",None),reason=str(exc)[:200])
        rows.append(row)
    (out/"LICENSE.txt").write_text("Capelli et al., EnviDat DOI 10.16904/envidat.186. Original database ODbL 1.0 https://opendatacommons.org/licenses/odbl/1-0/ . Retain attribution and separate rights.\n")
    d={"schema":"geo-obs-envidat-ros-originals/0.1","metadata_sha256":META_SHA,"published_windows":WINDOWS,"files":rows,"operational":False,"physical_validation":False,"ledger_eligible":False,
        "limitations":["Published windows are candidate historical events; not a new independent phase observation. No prediction skill from CSV inventory."]}
    d["sha256_receipt"]=sha(canonical(d));(out/"receipt.json").write_text(json.dumps(d,allow_nan=False)+"\n")
    print("EnviDat",[(x["name"],x["status"],x.get("records"),x.get("columns"),x.get("reason")) for x in rows])

def self_test():
    assert inspect_csv(b"date;value\n2019-01-01;1\n")["records"]==1

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    run(a.out)
if __name__=="__main__":main()
