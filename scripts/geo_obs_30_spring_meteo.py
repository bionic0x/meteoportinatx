#!/usr/bin/env python3
"""Frozen spring reanalysis context and French hourly archive inventory. No pixel truth."""
import argparse, csv, gzip, hashlib, io, json, math, subprocess, zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlencode, urlsplit

ART=17359342929
ZIP_SHA="3b29beef6f9402e434696b0cb48acbab377ad109ba479c53396f51c9c949ac4f"
RECEIPT_SHA="b397d65c951c03ab9a54be59a989bb204f1f6403b75da933aae7270c714fb0a8"
CASES={
 "T31TDG_03":("2025-03-15T10:59:45.94998Z",42.34803456,1.90487838,1700),
 "T31TCH_03":("2025-03-15T10:59:36.321167Z",42.54873924,1.67166740,2300),
 "T31TDG_05":("2025-05-16T10:49:27.298612Z",42.34803456,1.90487838,1700),
 "T31TCH_05":("2025-05-16T10:49:16.022358Z",42.54873924,1.67166740,2300)}
META="https://www.data.gouv.fr/api/1/datasets/donnees-climatologiques-de-base-horaires/"
ARCH="https://archive-api.open-meteo.com/v1/archive"
PREFIX="geo/runs/spring-meteo-20261220"
MIB=1024**2
def canon(d):return json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def time(s):return datetime.fromisoformat(s.replace("Z","+00:00"))
def dist(a,b,c,d):
    a,c=map(math.radians,(a,c));v=math.sin((a-c)/2)**2+math.cos(a)*math.cos(c)*math.sin(math.radians(b-d)/2)**2
    return 6371.0088*2*math.asin(math.sqrt(min(1,v)))
def source():
    b=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    assert len(b)==4241 and sha(b)==ZIP_SHA
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        assert z.namelist()==["seasonal-native.json"] and z.testzip() is None
        d=json.loads(z.read("seasonal-native.json"))
    h=d.pop("sha256_receipt");assert h==RECEIPT_SHA==sha(canon(d))
    assert {c["case"]:c["sensing_time"] for c in d["cases"]}=={k:v[0] for k,v in CASES.items()}
    return h
def allowed(url):
    u=urlsplit(url);h=u.hostname or ""
    return u.scheme=="https" and not u.username and not u.password and u.port in (None,443) and (h=="archive-api.open-meteo.com" or h=="meteofrance.s3.sbg.io.cloud.ovh.net" or h=="data.gouv.fr" or h.endswith(".data.gouv.fr") or h=="meteo.fr" or h.endswith(".meteo.fr") or h=="meteofrance.fr" or h.endswith(".meteofrance.fr"))
class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl):raise ValueError("unapproved redirect host")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
class Reader:
    def __init__(self,store):self.store=store;self.refs={};self.bytes=0;self.requests=0
    def get(self,name,url,limit,suffix,expected_bytes=None):
        assert allowed(url) and name not in self.refs
        self.requests+=1;assert self.requests<=11
        with build_opener(Redirect()).open(Request(url,headers={"User-Agent":"MeteoPortinatx-research","Accept-Encoding":"identity"}),timeout=90) as r:
            assert r.status==200 and allowed(r.geturl())
            final=r.geturl();etag=r.headers.get("ETag");declared=r.headers.get("Content-Length")
            if declared and int(declared)>limit:raise ValueError("source exceeds bounded transfer")
            b=r.read(limit+1)
        if not 0<len(b)<=limit or self.bytes+len(b)>144*MIB:raise ValueError("transfer cap")
        if expected_bytes is not None and len(b)!=expected_bytes:raise ValueError("catalogue byte mismatch")
        self.bytes+=len(b);q={"sha256":sha(b),"bytes":len(b),"url":url,"final_url":final,"etag":etag,"private_readback":False}
        if self.store:
            path=f"{PREFIX}/{name}/{q['sha256']}.{suffix}";self.store.put(path,b);assert self.store.get(path)==b;q.update(path=path,private_readback=True)
        self.refs[name]=q
        return b
def reanalysis(read,case,v,model,vars):
    s,lat,lon,z=v;t=time(s);days=[(t-timedelta(days=1)).date(),t.date()]
    url=ARCH+"?"+urlencode({"latitude":lat,"longitude":lon,"start_date":days[0].isoformat(),"end_date":days[1].isoformat(),"hourly":",".join(vars),"models":model,"timezone":"GMT","elevation":"nan","cell_selection":"nearest"})
    d=json.loads(read.get(case+"-"+model,url,MIB,"json"))
    h=d["hourly"];u=d["hourly_units"];times=[datetime.fromisoformat(x).replace(tzinfo=timezone.utc) for x in h["time"]]
    start=datetime.combine(days[0],datetime.min.time(),timezone.utc)
    assert times==[start+timedelta(hours=i) for i in range(48)] and d["utc_offset_seconds"]==0
    assert dist(lat,lon,float(d["latitude"]),float(d["longitude"]))<=30
    f=t.replace(minute=0,second=0,microsecond=0);ids=[i for i,x in enumerate(times) if f-timedelta(hours=24)<x<=f];assert len(ids)==24
    q={"model_requested":model,"source_kind":"OPEN_METEO_DERIVED_RESPONSE_NOT_NATIVE_CDS","latitude":d["latitude"],"longitude":d["longitude"],"elevation_m":d.get("elevation"),"distance_km":round(dist(lat,lon,d["latitude"],d["longitude"]),3),"downscaling":"disabled_by_request","floor_utc":f.isoformat(),"variables":{},"pixel_regime":"UNKNOWN"}
    for k in vars:
        assert len(h[k])==48 and k in u
        a=[h[k][i] for i in ids];assert all(x is None or math.isfinite(float(x)) for x in a)
        good=[float(x) for x in a if x is not None];q["variables"][k]={"unit":u[k],"valid_24h":len(good),"expected_24h":24,"floor_valid":a[-1] is not None}
        # Public receipt only counts and grid metadata. Private context preserves numerical source.
    return q
def catalogue(d):
    out={}
    for dept in ("09","66"):
        target=f"HOR_departement_{dept}_periode_2025-2026"
        a=[r for r in d["resources"] if r.get("title","").removesuffix(".csv.gz")==target]
        if len(a)!=1:raise ValueError("missing/ambiguous French archive title "+target)
        r=a[0];n=r.get("filesize")
        if isinstance(n,str) and n.isdigit():n=int(n)
        if not allowed(r["url"]):raise ValueError("unapproved catalogue URL hostname: "+str(urlsplit(r["url"]).hostname))
        if n is not None and (not isinstance(n,int) or n<=0):raise ValueError("invalid catalogue size")
        out[dept]={"id":r["id"],"title":target,"url":r["url"],"bytes":n,"last_modified":r.get("last_modified"),"checksum":r.get("checksum"),"bounded_download_eligible":n is None or n<=64*MIB}
    return out
def french_rows(b,dept):
    # Gzip/CSV: check decompressed length as bytes before decoding; preserve original gzip unchanged.
    rows={k:{} for k in CASES};seen=set();total=0
    with gzip.GzipFile(fileobj=io.BytesIO(b)) as gz:
        raw=gz.read(512*MIB+1)
    if len(raw)>512*MIB:raise ValueError("uncompressed cap")
    text=io.TextIOWrapper(io.BytesIO(raw),encoding="utf-8-sig",newline="")
    reader=csv.DictReader(text,delimiter=";")
    assert set(("NUM_POSTE","NOM_USUEL","LAT","LON","ALTI","AAAAMMJJHH","T","QT","U","QU","RR1","QRR1","GLO","QGLO","NEIGETOT","QNEIGETOT"))<=set(reader.fieldnames)
    windows={}
    for k,(s,lat,lon,z) in CASES.items():
        f=time(s).replace(minute=0,second=0,microsecond=0)
        windows[k]={(f-timedelta(hours=i)).strftime("%Y%m%d%H") for i in range(25)}
    for r in reader:
        total+=1
        if total>3000000:raise ValueError("row cap")
        t=r["AAAAMMJJHH"];code=r["NUM_POSTE"]
        if not code.startswith(dept) or len(code)!=8:raise ValueError("station identity")
        for k,ts in windows.items():
            if t not in ts:continue
            _,lat,lon,z=CASES[k];a,b,h=map(float,(r["LAT"],r["LON"],r["ALTI"]));dk=dist(lat,lon,a,b)
            if dk>35:continue
            if (k,code,t) in seen:raise ValueError("duplicate station/hour")
            seen.add((k,code,t));st=rows[k].setdefault(code,{"station":code,"name":r["NOM_USUEL"],"lat":a,"lon":b,"altitude_m":h,"distance_km":round(dk,3),"elevation_difference_m":h-z,"hours":0,"variables":{x:{"nonmissing":0,"qc":{}} for x in ("T","U","RR1","GLO","NEIGETOT")}})
            if (a,b,h)!=(st["lat"],st["lon"],st["altitude_m"]):raise ValueError("station location changes within support")
            st["hours"]+=1
            for x,v in st["variables"].items():
                q=r.get("Q"+x) or "MISSING";v["qc"][q]=v["qc"].get(q,0)+1;v["nonmissing"]+=int(bool(r.get(x,"").strip()))
    return {"rows":total,"decompressed_bytes":len(raw),"candidates":{k:sorted(v.values(),key=lambda x:(x["distance_km"],x["station"])) for k,v in rows.items()},"qc_policy":"CODES_PRESERVED_NOT_ADMITTED_PENDING_PRODUCER_SEMANTICS","pixel_regime":"UNKNOWN"}
def run(private):
    store=None
    if private:
        from archive_store import GDriveStore
        store=GDriveStore()
    read=Reader(store);out={"schema":"geo-obs30-spring-meteo/1","physical_validation":False,"ledger_eligible":False,"pixel_regime":"UNKNOWN","native_cds":"BLOCKED_NO_AUTHORIZED_KEY_IN_THIS_PUBLIC_PROBE","reanalysis":{},"france":{},"errors":{}}
    out["source_receipt_sha256"]=source()
    for k,v in CASES.items():
        out["reanalysis"][k]={}
        for model,vs in (("era5_land",("temperature_2m","relative_humidity_2m","snow_depth")),("era5",("precipitation","shortwave_radiation"))):
            try:out["reanalysis"][k][model]=reanalysis(read,k,v,model,vs)
            except Exception as e:out["errors"][k+"-"+model]=type(e).__name__
    try:
        out["french_catalogue"]=catalogue(json.loads(read.get("mf-catalogue",META,16*MIB,"json")))
    except Exception as e:out["errors"]["mf-catalogue"]=type(e).__name__+": "+str(e)[:200]
    if private:
        for dept,r in out.get("french_catalogue",{}).items():
            try:
                if not r["bounded_download_eligible"]:raise ValueError("catalogue file exceeds cap")
                b=read.get("mf-"+dept,r["url"],64*MIB,"csv.gz",r["bytes"])
                ck=r.get("checksum") or {}
                if ck.get("type")=="sha256":assert sha(b)==ck["value"]
                out["france"][dept]=french_rows(b,dept)
            except Exception as e:out["errors"]["mf-"+dept]=type(e).__name__+": "+str(e)[:200]
    out.update(sources=read.refs,requests=read.requests,bytes_received=read.bytes,private_archive=private)
    out["status"]="REAL_COMPLEMENTARY_CONTEXT" if not out["errors"] else "PARTIAL_OR_BLOCKED"
    out["sha256_receipt"]=sha(canon(out));return out
def selftest():
    assert dist(42,1,42,1)==0 and len(CASES)==4 and not allowed("http://www.data.gouv.fr") and not allowed("https://data.gouv.fr.evil.invalid")
    assert allowed("https://meteofrance.s3.sbg.io.cloud.ovh.net/f.csv.gz") and not allowed("https://another.s3.sbg.io.cloud.ovh.net/f.csv.gz")
    d={"resources":[{"title":f"HOR_departement_{x}_periode_2025-2026","id":x,"url":"https://static.data.gouv.fr/f.csv.gz","filesize":123} for x in ("09","66")]}
    assert set(catalogue(d))=={"09","66"}
    print("Fixed roster, source allowlist, catalogue uniqueness PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:selftest()
    else:
        if not a.out or a.out.exists():p.error("new output required")
        d=run(a.private_archive);a.out.write_bytes(canon(d));print(d["status"],d["requests"],d["bytes_received"],d["errors"])
        # A partial receipt is not a successful acquisition; preserve it but fail.
        raise SystemExit(0 if d["status"]=="REAL_COMPLEMENTARY_CONTEXT" else 2)
