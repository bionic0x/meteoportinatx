#!/usr/bin/env python3
"""Bounded public CAAML acquisition and measured-variable inventory, never imputation."""
import argparse,io,json,zipfile,math
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from geo_obs_spatial_operator import canonical,sha

URLS={
"rain_on_snow":"https://www.envidat.ch/dataset/9e303b80-9c88-407c-b926-e8f2f7eb63da/resource/f7ac1de9-3b24-47fa-9f67-cd6560674a18/download/profiles.zip",
"pst_profile":"https://www.envidat.ch/dataset/938ce90f-e917-4838-af40-e2e161a22122/resource/11c65ad1-4d24-48f9-a4b4-d5ab446f0327/download/202101191100.simpleprofile.caaml"}
CAP=30_000_000

def local(tag):return tag.rsplit("}",1)[-1]
def inspect(raw):
    if len(raw)>2_000_000 or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise ValueError("XML limits")
    root=ET.fromstring(raw)
    if not root.tag.startswith("{") or "caaml" not in root.tag.lower():raise ValueError("not CAAML namespace")
    counts={};measurements={}
    for x in root.iter():
        k=local(x.tag);counts[k]=counts.get(k,0)+1
        if k in ("density","snowTemp","temp","lwc","liquidWaterContent","thickness","depthTop","depth","height","thermalConductivity"):
            val=(x.text or "").strip()
            if val:
                try:v=float(val)
                except ValueError:v=val
                if isinstance(v,float) and not math.isfinite(v):raise ValueError("nonfinite")
                measurements.setdefault(k,[]).append({"value":v,"uom":x.attrib.get("uom")})
    profiles={k:counts.get(k,0) for k in ("stratProfile","densityProfile","tempProfile","lwcProfile","Layer","Obs","SnowProfile")}
    return {"sha256":sha(raw),"root":root.tag,"profile_tags":profiles,"measurements":measurements,
            "observed_layer_initialization_admitted":False,"reason":"Independent variable inventory; depth support, uncertainty, conductivity and observation chronology not jointly established."}

def run(out):
    out.mkdir(exist_ok=False);sources=[]
    for key,url in URLS.items():
        row={"source":key,"url":url,"status":"UNKNOWN","profiles":[]}
        try:
            with urlopen(Request(url,headers={"User-Agent":"MeteoPortinatx research"}),timeout=45) as r:
                if not (urlsplit(r.geturl()).hostname or "").endswith("envidat.ch"):raise ValueError("unexpected host")
                raw=r.read(CAP+1)
            if len(raw)>CAP:raise ValueError("download cap")
            filename=key+(".zip" if key=="rain_on_snow" else ".caaml")
            (out/filename).write_bytes(raw);row.update(file=filename,sha256=sha(raw),bytes=len(raw))
            if key=="rain_on_snow":
                with zipfile.ZipFile(io.BytesIO(raw)) as z:
                    info=[i for i in z.infolist() if i.filename.lower().endswith((".caaml",".xml")) and not i.is_dir()]
                    if len(info)>300 or sum(i.file_size for i in info)>30_000_000 or len(set(z.namelist()))!=len(z.namelist()):raise ValueError("ZIP limits")
                    for i in info:
                        try:row["profiles"].append({"member":i.filename,**inspect(z.read(i))})
                        except (ValueError,ET.ParseError) as exc:row["profiles"].append({"member":i.filename,"rejected":type(exc).__name__})
            else:row["profiles"].append({"member":filename,**inspect(raw)})
            row["status"]="INVENTORIED"
        except Exception as exc:row.update(error_type=type(exc).__name__,http_status=getattr(exc,"code",None),reason=str(exc)[:160])
        sources.append(row)
    d={"schema":"geo-obs-caaml-real-source-inventory/0.1","sources":sources,"operational":False,"physical_validation":False,"ledger_eligible":False,
        "limitations":["Historical Swiss field profiles, not Pyrenees current initialization; no calibration or validation claim from schema inspection.",
        "Source licence review required before distributing raw bytes. Do not execute pickle, scripts or embedded XML references."]}
    d["sha256_receipt"]=sha(canonical(d));(out/"receipt.json").write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("CAAML",[{k:v for k,v in x.items() if k!="profiles"}|{"profiles":len(x["profiles"]),"parsed":sum("sha256" in y for y in x["profiles"])} for x in sources])

def self_test():
    b=b'<SnowProfile xmlns="http://caaml.org/Schemas/V5.0"><density uom="kgm-3">300</density></SnowProfile>'
    assert inspect(b)["measurements"]["density"][0]["value"]==300
    try:inspect(b'<!DOCTYPE test><test/>')
    except ValueError:pass
    else:raise AssertionError("DTD admitted")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    run(a.out)
if __name__=="__main__":main()
