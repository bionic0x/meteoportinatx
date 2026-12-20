#!/usr/bin/env python3
"""Bounded public WFJ instrument acquisition. Preserve exact bytes and errors, no joins."""
import argparse
import collections
import io
import json
import re
import zipfile
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, quote, unquote
from urllib.request import build_opener, HTTPRedirectHandler, Request
from xml.etree import ElementTree as ET
from geo_obs_spatial_operator import canonical,sha

DOIS={"gps":"10.16904/envidat.56","ice_layers":"10.16904/envidat.170",
      "rhossa":"10.16904/envidat.151"}
HOSTS={"www.envidat.ch","envidat.ch","api.datacite.org","zhc-c.s3.cloud.switch.ch",
       "zhw-b.s3.cloud.switch.ch"}
PER_FILE=25_000_000
TOTAL=75_000_000
MAX_REQUESTS=24

def allowed(url):
    p=urlsplit(url)
    return p.scheme=="https" and p.hostname in HOSTS and p.port in (None,443) and not p.username and not p.password

class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl):
            raise ValueError("unapproved redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def safe_name(url):
    name=unquote(urlsplit(url).path.rsplit("/",1)[-1])
    if not name or not re.fullmatch(r"[a-zA-Z0-9_.-]+",name) or name in (".",".."):
        raise ValueError("unsafe resource name")
    return name

def catalogue_descriptor(url):
    p=urlsplit(url)
    if p.scheme!="https" or p.hostname!="envicloud.wsl.ch":
        return None
    d=parse_qs(p.fragment.lstrip("/?"))
    bucket=d.get("bucket",[None])[0];prefix=d.get("prefix",[None])[0]
    if not bucket or not prefix or not allowed(bucket) or not bucket.endswith("/"):
        return None
    if not prefix.startswith("10.16904") or ".." in prefix.split("/"):
        return None
    return bucket,prefix.rstrip("/")+"/"

def listing(raw,bucket,prefix):
    root=ET.fromstring(raw);out=[]
    for c in root.findall("{*}Contents"):
        k=c.findtext("{*}Key");n=int(c.findtext("{*}Size"))
        if not k.startswith(prefix) or n<0:
            raise ValueError("catalogue key/support mismatch")
        if not k.endswith("/"):
            out.append({"url":bucket+quote(k,safe="/"),"size":n,"key":k})
    return {"entries":out,"truncated":root.findtext("{*}IsTruncated")=="true"}

def inventory(raw,name):
    if name.lower().endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist()
            if len(infos)>10000 or len(set(z.namelist()))!=len(infos):
                raise ValueError("ZIP inventory limit/duplicates")
            uncompressed=sum(x.file_size for x in infos)
            if uncompressed>150_000_000:
                return {"members":len(infos),"uncompressed_bytes":uncompressed,"crc":"NOT_CHECKED_LIMIT"}
            if z.testzip() is not None:
                raise ValueError("CRC")
            return {"members":len(infos),"uncompressed_bytes":uncompressed,"crc":"PASS",
                    "member_inventory":[{"name":x.filename,"bytes":x.file_size,"crc32":f"{x.CRC:08x}"} for x in infos]}
    if name.lower().endswith((".txt",".csv",".smet",".tsv",".dat")):
        try:
            t=raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return {"text_encoding":"UNKNOWN"}
        lines=t.splitlines()
        return {"text_encoding":"utf-8","lines":len(lines),"first_lines":lines[:12]}
    return {"status":"OPAQUE_ORIGINAL"}

def run(out):
    out.mkdir(exist_ok=False)
    opener=build_opener(Redirect())
    receipts=[]
    budget={"requests":0,"bytes":0}
    def fetch(url,cap):
        if not allowed(url) or budget["requests"]>=MAX_REQUESTS or budget["bytes"]>=TOTAL:
            raise ValueError("request/budget gate")
        budget["requests"]+=1
        limit=min(cap,TOTAL-budget["bytes"])
        with opener.open(Request(url,headers={"User-Agent":"MeteoPortinatx research","Accept-Encoding":"identity"}),timeout=25) as r:
            if not allowed(r.geturl()):
                raise ValueError("final host")
            size=r.headers.get("Content-Length")
            if size is not None and int(size)>limit:
                raise ValueError("declared size exceeds cap")
            raw=r.read(limit+1)
            final=r.geturl()
        budget["bytes"]+=len(raw)
        if len(raw)>limit:raise ValueError("byte cap")
        return raw,final
    def failure(exc):
        return {"status":"UNKNOWN","error_type":type(exc).__name__,"http_status":getattr(exc,"code",None),
                "reason":str(exc)[:240]}
    for key,doi in DOIS.items():
        p=out/key;p.mkdir()
        row={"source":key,"doi":doi,"metadata":None,"catalogues":[],"resources":[]}
        receipts.append(row)
        try:
            raw,final=fetch("https://api.datacite.org/dois/"+doi,1_000_000)
            d=json.loads(raw)["data"]
            if d["id"].lower()!=doi:raise ValueError("DOI identity")
            attrs=d["attributes"];rights=attrs.get("rightsList",[])
            (p/"datacite.json").write_bytes(raw)
            row["metadata"]={"status":"VERIFIED","sha256":sha(raw),"bytes":len(raw),"url":final,
                             "title":attrs.get("titles"),"rights":rights,"dates":attrs.get("dates")}
            terms=" ".join(str(x.get(k,"")) for x in rights for k in ("rights","rightsUri","rightsIdentifier")).lower()
            if not any(t in terms for t in ("cc-by-4.0","creativecommons.org/licenses/by/","odbl","cc0","creativecommons.org/publicdomain/zero")):
                row["license_gate"]="UNKNOWN_NO_RAW_ACQUISITION"
                continue
            row["license_gate"]="PERMISSIVE_WITH_ORIGINAL_NOTICES"
            urls=[x["relatedIdentifier"] for x in attrs.get("relatedIdentifiers",[])
                  if x.get("relatedIdentifierType")=="URL" and x.get("relationType") in ("IsRequiredBy","HasPart")]
            candidates={}
            for u in urls:
                if allowed(u) and not urlsplit(u).fragment:
                    candidates[u]={"url":u,"size":None}
                desc=catalogue_descriptor(u)
                if desc is None:continue
                bucket,prefix=desc
                cat_url=bucket+"?list-type=2&prefix="+quote(prefix,safe="")
                cat={"url":cat_url,"prefix":prefix}
                row["catalogues"].append(cat)
                try:
                    b,f=fetch(cat_url,2_000_000)
                    v=listing(b,bucket,prefix)
                    name=f"catalogue-{len(row['catalogues'])}.xml"
                    (p/name).write_bytes(b)
                    cat.update(status="VERIFIED",sha256=sha(b),file=name,**v)
                    for x in v["entries"]:candidates[x["url"]]=x
                except Exception as exc:cat.update(failure(exc))
            # Prefer exact catalogue object with size over duplicate download link;
            # keep aliases recorded. No guessing paths or selecting based on results.
            groups=collections.defaultdict(list)
            for x in candidates.values():
                try:groups[safe_name(x["url"]).lower()].append(x)
                except ValueError:row["resources"].append({**x,"status":"UNSAFE_NAME"})
            names=sorted(groups,key=lambda n:(not ("readme" in n or "license" in n),n))
            for n in names:
                xs=groups[n]
                # Different URLs with same basename may contain different files:
                # only deduplicate identical URL; retain distinct candidates in audit.
                for j,x in enumerate(sorted(xs,key=lambda y:(y["size"] is None,y["url"]))):
                    q={**x,"status":"NOT_ATTEMPTED"};row["resources"].append(q)
                    if j>0 and any(y.get("status")=="CAPTURED" and y.get("basename")==n for y in row["resources"]):
                        q.update(status="ALTERNATE_LOCATION_NOT_VERIFIED",basename=n);continue
                    if x["size"] is not None and x["size"]>PER_FILE:
                        q["status"]="DECLARED_SIZE_LIMIT";continue
                    if budget["requests"]>=MAX_REQUESTS or budget["bytes"]>=TOTAL:
                        q["status"]="GLOBAL_BUDGET_LIMIT";continue
                    try:
                        b,final=fetch(x["url"],PER_FILE)
                        if x["size"] is not None and len(b)!=x["size"]:raise ValueError("catalogue size mismatch")
                        name=f"{len(row['resources']):03d}-"+safe_name(x["url"])
                        (p/name).write_bytes(b)
                        q.update(status="CAPTURED",file=name,basename=n,bytes=len(b),sha256=sha(b),final_url=final)
                        try:q["inventory"]=inventory(b,name)
                        except Exception as exc:q["inventory"]={**failure(exc),"status":"INVENTORY_REJECTED"}
                    except Exception as exc:q.update(failure(exc))
        except Exception as exc:row["metadata"]=failure(exc)
    return {"schema":"geo-obs-wfj-complementary-original-capture/0.1","sources":receipts,
            "budget":budget,"limits":{"per_file_bytes":PER_FILE,"total_bytes":TOTAL,"requests":MAX_REQUESTS},
            "limitations":["Public original acquisition only; no timestamp, units, footprint or physical validation inferred.",
                           "GPS retrieval is a 24h average in Koch et al. 2019; never use as instantaneous 30min initialization.",
                           "Preserve DataCite rights and original notices; alternate locations not verified unless actually read."],
            "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    assert not allowed("https://www.envidat.ch.evil.invalid/x")
    assert not allowed("https://www.envidat.ch:444/x")
    assert catalogue_descriptor("https://envicloud.wsl.ch/#/?bucket=https://zhc-c.s3.cloud.switch.ch/envidat-doi/&prefix=10.16904_envidat.56/data/gps")==("https://zhc-c.s3.cloud.switch.ch/envidat-doi/","10.16904_envidat.56/data/gps/")
    assert inventory(b"a,b\n1,2\n","x.csv")["lines"]==2
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    d=run(a.out);d["sha256_receipt"]=sha(canonical(d))
    (a.out/"receipt.json").write_text(json.dumps(d,allow_nan=False)+"\n")
    for x in d["sources"]:
        print("WFJ complementary",x["source"],x["metadata"],[(q.get("url"),q.get("status"),q.get("bytes"),q.get("sha256"),q.get("reason")) for q in x["resources"]])
    print("WFJ capture receipt",d["sha256_receipt"],d["budget"])
if __name__=="__main__":main()
