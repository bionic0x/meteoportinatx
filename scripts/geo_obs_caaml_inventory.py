#!/usr/bin/env python3
"""Bounded public CAAML acquisition and measured-variable inventory, never imputation."""
import argparse,io,json,zipfile,math,subprocess
from pathlib import Path
from urllib.request import Request,build_opener,HTTPRedirectHandler,urlopen
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from geo_obs_spatial_operator import canonical,sha

URLS={
"rain_on_snow":"https://www.envidat.ch/dataset/9e303b80-9c88-407c-b926-e8f2f7eb63da/resource/f7ac1de9-3b24-47fa-9f67-cd6560674a18/download/profiles.zip",
"pst_profile":"https://www.envidat.ch/dataset/938ce90f-e917-4838-af40-e2e161a22122/resource/11c65ad1-4d24-48f9-a4b4-d5ab446f0327/download/202101191100.simpleprofile.caaml"}
CAP=30_000_000
FIRST_ARTIFACT=17336305844
FIRST_ZIP_SHA="da406d2fc8073b7f060a1e951a7d93b6452ee27370331da7bad76b4bf3871617"
FIRST_RECEIPT_SHA="52df591b6f7507a2a6460d8604fa561ffa53cbabffffa816f65b4c60d9593a0d"
DOIS={"rain_on_snow":"10.16904/envidat.186","pst_profile":"10.16904/envidat.679"}
SECOND_ARTIFACT=17336036716
SECOND_ZIP_SHA="c3fbd612aaea25a07b595a7f2d0391a51a59cbb527ed944cfdd1d0233c9cc89f"
SECOND_RECEIPT_SHA="5fc3d2bef192494cfc058b3381fe4112312ea499775b24b04f4c67e029b6feb2"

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

def first_receipt():
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{FIRST_ARTIFACT}/zip"],capture_output=True,check=True,timeout=60).stdout
    if len(raw)!=285413 or sha(raw)!=FIRST_ZIP_SHA:raise ValueError("first ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:raise ValueError("first CRC")
        b=z.read("geo-obs-caaml/receipt.json")
    d=json.loads(b);h=d.pop("sha256_receipt")
    if h!=FIRST_RECEIPT_SHA or sha(canonical(d))!=h:raise ValueError("first receipt identity")
    return b

def allowed(url):
    p=urlsplit(url);host=p.hostname or ""
    return p.scheme=="https" and not p.username and not p.password and p.port in (None,443) and (
        host=="envidat.ch" or host.endswith(".envidat.ch") or host=="wsl.ch" or host.endswith(".wsl.ch") or host=="zhw-b.s3.cloud.switch.ch")

class OfficialRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl):
            raise ValueError("unapproved redirect host: "+str(urlsplit(newurl).hostname))
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def metadata(doi,out,key):
    try:
        url="https://api.datacite.org/dois/"+doi
        with urlopen(Request(url,headers={"Accept":"application/vnd.api+json","User-Agent":"MeteoPortinatx research"}),timeout=30) as r:
            if urlsplit(r.geturl()).hostname!="api.datacite.org":raise ValueError("metadata host")
            raw=r.read(1_000_001)
        if len(raw)>1_000_000:raise ValueError("metadata cap")
        data=json.loads(raw)["data"]
        if data["id"].lower()!=doi.lower():raise ValueError("DOI identity")
        attrs=data["attributes"];rights=attrs.get("rightsList",[])
        # Archive public dataset raw data only under an explicitly permissive machine-readable licence.
        terms=" ".join(str(x.get(k,"")) for x in rights for k in ("rights","rightsUri","rightsIdentifier")).lower()
        permissive=any(s in terms for s in ("creativecommons.org/licenses/by/","cc-by-4.0","creativecommons.org/publicdomain/zero","cc0-1.0"))
        file=key+"-datacite.json";(out/file).write_bytes(raw)
        return {"status":"VERIFIED","doi":doi,"rights":rights,"metadata_sha256":sha(raw),"metadata_file":file,"permissive_raw_archive":permissive}
    except Exception as exc:return {"status":"UNKNOWN","doi":doi,"error_type":type(exc).__name__,"http_status":getattr(exc,"code",None),"permissive_raw_archive":False}

def second_receipt(out):
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{SECOND_ARTIFACT}/zip"],capture_output=True,check=True,timeout=60).stdout
    if len(raw)!=424904 or sha(raw)!=SECOND_ZIP_SHA:raise ValueError("second ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:raise ValueError("second CRC")
        b=z.read("geo-obs-caaml/receipt.json");d=json.loads(b);h=d.pop("sha256_receipt")
        if h!=SECOND_RECEIPT_SHA or sha(canonical(d))!=h:raise ValueError("second receipt")
        (out/"second-rejected-receipt.json").write_bytes(b)
        meta={}
        for x in d["sources"]:
            key=x["source"];m=x["metadata"]
            rawmeta=z.read("geo-obs-caaml/"+m["metadata_file"])
            if sha(rawmeta)!=m["metadata_sha256"] or json.loads(rawmeta)["data"]["id"].lower()!=DOIS[key]:raise ValueError("metadata identity")
            (out/m["metadata_file"]).write_bytes(rawmeta)
            rights={v.get("rightsIdentifier","").lower() for v in m["rights"]}
            expected={"odbl-1.0"} if key=="rain_on_snow" else {"cc-by-4.0"}
            if rights!=expected:raise ValueError("license differs")
            meta[key]={**m,"permissive_raw_archive":True,"archive_license":next(iter(expected)),
                       "rights_scope":"Original dataset archive with intact notices; ODbL separate inventory under ODbL, no relicensing of individual contents."}
    return meta

def run(out):
    out.mkdir(exist_ok=False);sources=[]
    (out/"first-rejected-receipt.json").write_bytes(first_receipt())
    opener=build_opener(OfficialRedirect())
    frozen_meta=second_receipt(out)
    (out/"LICENSE-ATTRIBUTION.txt").write_text("Capelli, A., Koch, F., Marty, C., Henkel, P., Schweizer, J. (2020). Snow water equivalent measurements with low-cost GNSS receivers along a steep elevation gradient in the Eastern Swiss Alps. EnviDat. DOI 10.16904/envidat.186. Original database and derived inventory under ODbL 1.0: https://opendatacommons.org/licenses/odbl/1-0/ . Preserve all original notices and separate rights in individual contents.\\nBergfeld, B., van Herwijnen, A. (2025). Sub-Rayleigh to supershear fracture transition in long Propagation Saw Tests. EnviDat. DOI 10.16904/envidat.679. CC BY 4.0: https://creativecommons.org/licenses/by/4.0/ . Original files unmodified; measurements inventory derived.\\n",encoding="utf-8")
    for key,url in URLS.items():
        row={"source":key,"url":url,"status":"UNKNOWN","profiles":[],"metadata":frozen_meta[key]}
        try:
            if not row["metadata"]["permissive_raw_archive"]:raise ValueError("licence not verified for raw archive")
            with opener.open(Request(url,headers={"User-Agent":"MeteoPortinatx research"}),timeout=45) as r:
                if not allowed(r.geturl()):raise ValueError("unapproved final host")
                row["download_host"]=urlsplit(r.geturl()).hostname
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
    d={"schema":"geo-obs-caaml-real-source-inventory/0.3","first_rejected_receipt_sha256":FIRST_RECEIPT_SHA,"second_rejected_receipt_sha256":SECOND_RECEIPT_SHA,"sources":sources,"operational":False,"physical_validation":False,"ledger_eligible":False,
        "limitations":["Historical Swiss field profiles, not Pyrenees current initialization; no calibration or validation claim from schema inspection.",
        "Original source notices and dataset attribution retained; ODbL and CC BY inventories separated by source. Individual content rights and adapted database terms must be reviewed before further redistribution. Do not execute pickle, scripts or embedded XML references."]}
    d["sha256_receipt"]=sha(canonical(d));(out/"receipt.json").write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print("CAAML",[{k:v for k,v in x.items() if k!="profiles"}|{"profiles":len(x["profiles"]),"parsed":sum("sha256" in y for y in x["profiles"])} for x in sources])

def self_test():
    b=b'<SnowProfile xmlns="http://caaml.org/Schemas/V5.0"><density uom="kgm-3">300</density></SnowProfile>'
    assert inspect(b)["measurements"]["density"][0]["value"]==300
    assert allowed("https://envicloud.wsl.ch/public") and allowed("https://zhw-b.s3.cloud.switch.ch/public") and not allowed("https://wsl.ch.evil.test/public")
    try:inspect(b'<!DOCTYPE test><test/>')
    except ValueError:pass
    else:raise AssertionError("DTD admitted")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    run(a.out)
if __name__=="__main__":main()
