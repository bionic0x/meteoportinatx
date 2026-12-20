#!/usr/bin/env python3
"""Independent station context for four frozen Sentinel-2 scenes; no pixel truth."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib, io, json, math, re, subprocess, zipfile
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.parse import urlencode

HOST="https://analisi.transparenciacatalunya.cat/resource/"
CASES={
 "T31TDG_01":("2025-01-04T10:59:21.25254Z",42.34803456,1.90487838,1700),
 "T31TCH_04":("2025-04-01T10:49:38.512106Z",42.54873924,1.67166740,2300),
 "T31TDG_07":("2025-07-02T10:49:44.590247Z",42.34803456,1.90487838,1700),
 "T31TCH_10":("2025-10-01T10:59:28.457803Z",42.54873924,1.67166740,2300)}
ART=17337577294
ART_SHA="0bf5a9de89ca043851bf5f543f0c76109db9f326b0cc48cd5cbd0528c2ccd004"
CODES=("32","33","35","36","38")
MAX=2*1024*1024
def sha(x):return hashlib.sha256(x).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def date(s):
    v=datetime.fromisoformat(s.replace("Z","+00:00"))
    return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc)
def km(a,b,c,d):
    x,y=map(math.radians,(a,c));z=math.sin((y-x)/2)**2+math.cos(x)*math.cos(y)*math.sin(math.radians(d-b)/2)**2
    return 6371.0088*2*math.asin(math.sqrt(min(1,z)))
def interval(s):
    t=date(s); f=t.replace(minute=t.minute//30*30,second=0,microsecond=0)
    return f-timedelta(hours=24),f,f+timedelta(minutes=30)
def station_selection(rows,s,lat,lon,z):
    t=date(s);found={}
    for x in rows:
        try:
            if x.get("codi_tipus")!="A" or date(x["data_inici"])>t or (x.get("data_fi") and date(x["data_fi"])<=t):continue
            code=x["codi_estacio"];h=float(x["altitud"]);dist=km(lat,lon,float(x["latitud"]),float(x["longitud"]))
            if not re.fullmatch(r"[A-Z0-9]{2}",code) or dist>25:continue
            r={"station":code,"altitude_m":h,"distance_km":round(dist,4),"elevation_difference_m":h-z}
            if code in found and r!=found[code]:raise ValueError("ambiguous active station metadata")
            found[code]=r
        except (KeyError,TypeError):continue
    nearest=sorted(found.values(),key=lambda x:(x["distance_km"],x["station"]))
    comparable=sorted((r for r in nearest if abs(r["elevation_difference_m"])<=300),key=lambda x:(x["distance_km"],x["station"]))
    out=nearest[:1]
    out+= [r for r in comparable if r not in out][:1]
    if len(out)==1:out += [r for r in nearest if r not in out][:1]
    return out
def source():
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    if len(raw)!=4174 or sha(raw)!=ART_SHA:raise ValueError("native source identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None:raise ValueError("source CRC")
        d=json.loads(z.read("seasonal-native.json"))
    h=d.pop("sha256_receipt")
    if h!=sha(canon(d)) or d["status"]!="REAL_NATIVE_SEASONAL":raise ValueError("native receipt")
    if {r["case"]:r["sensing_time"] for r in d["cases"]}!={k:v[0] for k,v in CASES.items()}:raise ValueError("scene timing mismatch")
    return h
class Read:
    def __init__(self,store):self.store=store;self.requests=0;self.bytes=0;self.refs={}
    def get(self,dataset,name,params):
        self.requests+=1
        if self.requests>12:raise ValueError("request cap")
        url=HOST+dataset+".json?"+urlencode(params)
        with urlopen(Request(url,headers={"Accept":"application/json","User-Agent":"MeteoPortinatx-research"}),timeout=45) as r:
            if r.status!=200 or r.geturl()!=url:raise ValueError("source identity")
            b=r.read(MAX+1)
        if len(b)>MAX or self.bytes+len(b)>16*1024*1024:raise ValueError("transfer cap")
        self.bytes+=len(b);rows=json.loads(b)
        if not isinstance(rows,list) or len(rows)>=int(params["$limit"]):raise ValueError("incomplete response")
        ref={"url":url,"sha256":sha(b),"bytes":len(b),"rows":len(rows),"private_readback":False}
        if self.store:
            path=f"geo/runs/xema-history-20261220/{name}/{ref['sha256']}.json"
            self.store.put(path,b)
            if self.store.get(path)!=b:raise ValueError("archive readback")
            ref.update(path=path,private_readback=True)
        self.refs[name]=ref
        return rows
def audit(rows,station,s,units):
    a,f,b=interval(s);seen=set();data={c:{} for c in CODES};rejected=0;selected=0;rejection_reasons={};qc_base_counts={}
    for r in rows:
        c=str(r["codi_variable"]);t=date(r["data_lectura"])
        if r["codi_estacio"]!=station or not a<=t<b:raise ValueError("query mismatch")
        if c not in data:continue
        selected+=1
        flag=str(r.get("codi_estat","MISSING"));base=str(r.get("codi_base","MISSING"))
        combo=flag+"/"+base;qc_base_counts[combo]=qc_base_counts.get(combo,0)+1
        if (c,t) in seen:raise ValueError("duplicate observation")
        seen.add((c,t))
        if flag!="V" or base!="SH" or t.minute not in (0,30) or t.second or t.microsecond:
            why="qc_not_V" if flag!="V" else "base_not_SH" if base!="SH" else "timestamp_not_half_hour"
            rejection_reasons[why]=rejection_reasons.get(why,0)+1
            rejected+=1;continue
        v=float(r["valor_lectura"])
        if not math.isfinite(v) or c in ("35","36","38") and v<0 or c=="33" and not 0<=v<=100:raise ValueError("invalid numeric observation")
        data[c][t]=v
    expected=[a+timedelta(minutes=30*i) for i in range(48)]
    summary={}
    for c,v in data.items():
        prev=[v[t] for t in expected if t in v]
        summary[c]={"unit":units[c],"valid_previous_24h":len(prev),"expected_previous_24h":48,
            "sensing_interval_valid":f in v,"sensing_value":v.get(f),
            "previous_24h_min":min(prev) if prev else None,"previous_24h_max":max(prev) if prev else None,
            "previous_24h_total":sum(prev) if c=="35" and len(prev)==48 else None}
    assert selected==rejected+sum(len(v) for v in data.values())
    complete=all(v["valid_previous_24h"]==48 and v["sensing_interval_valid"] for v in summary.values())
    return {"returned":len(rows),"selected_variables_rows":selected,"rejected":rejected,"rejection_reasons":rejection_reasons,"qc_base_counts":qc_base_counts,"complete_five_variables":complete,"variables":summary,
        "regime_scope":"station context only; no phase/precipitation or snow truth inferred for pixel",
        "pixel_regime":"UNKNOWN","sensing_interval_utc":[f.isoformat(),b.isoformat()]}
def run(private):
    store=None
    if private:
        from archive_store import GDriveStore
        store=GDriveStore()
    read=Read(store);out={"schema":"geo-obs-20-xema-history/1","status":"UNKNOWN","cases":[],
        "physical_validation":False,"ledger_eligible":False,"licence_review":"BLOCKED","raw_published":False}
    try:
        out["native_receipt_sha256"]=source()
        m=read.get("yqwd-vj5e","stations",{"$limit":"2000"})
        v=read.get("4fb2-n3yi","variables",{"$limit":"1000"})
        units={}
        for c in CODES:
            matches=[r for r in v if str(r["codi_variable"])==c]
            if len(matches)!=1:raise ValueError("variable identity")
            units[c]=matches[0]["unitat"]
        out["variable_units"]=units
        for key,(s,lat,lon,z) in CASES.items():
            r={"case":key,"sensing_utc":s,"station_candidates":station_selection(m,s,lat,lon,z),"status":"UNKNOWN","pixel_regime":"UNKNOWN"}
            out["cases"].append(r)
            a,f,b=interval(s)
            for x in r["station_candidates"]:
                code=x["station"]
                where=f"codi_estacio='{code}' AND data_lectura >= '{a.isoformat()[:19]}' AND data_lectura < '{b.isoformat()[:19]}'"
                rows=read.get("nzvn-apee",key+"-"+code,{"$where":where,"$limit":"4000","$order":"data_lectura,codi_variable"})
                detail=audit(rows,code,s,units)
                x["audit"]=detail
                if not private:
                    for q in detail["variables"].values():
                        for k in ("sensing_value","previous_24h_min","previous_24h_max","previous_24h_total"):q.pop(k)
            if any(x["audit"]["returned"] for x in r["station_candidates"]):r["status"]="REAL_STATION_CONTEXT"
            r["coverage_status"]="COMPLETE_STATION_CONTEXT" if any(x["audit"]["complete_five_variables"] for x in r["station_candidates"]) else "PARTIAL_QC_OR_SUPPORT"
        out["status"]="REAL_STATION_CONTEXT" if all(r["status"]=="REAL_STATION_CONTEXT" for r in out["cases"]) else "PARTIAL_OR_BLOCKED"
    except Exception as e:out.update(status="PARTIAL_OR_BLOCKED",error=type(e).__name__+": "+str(e)[:250])
    out.update(sources=read.refs,requests=read.requests,bytes_received=read.bytes)
    if private:
        # Keep numeric details only in private immutable archive; public receipt retains counts/hashes.
        raw=canon(out);path=f"geo/runs/xema-history-20261220/private-context/{sha(raw)}.json"
        store.put(path,raw)
        if store.get(path)!=raw:raise ValueError("context readback")
        out["private_context"]={"path":path,"sha256":sha(raw),"bytes":len(raw),"readback_verified":True}
        for r in out["cases"]:
            for x in r["station_candidates"]:
                for q in x.get("audit",{}).get("variables",{}).values():
                    for k in ("sensing_value","previous_24h_min","previous_24h_max","previous_24h_total"):q.pop(k,None)
    out["sha256_receipt"]=sha(canon(out))
    return out
def selftest():
    a,f,b=interval(CASES["T31TDG_01"][0]);assert (f-a).total_seconds()==86400 and (b-f).total_seconds()==1800
    assert km(42,1,42,1)==0
    assert audit([], "XX", CASES["T31TDG_01"][0],{c:"unknown" for c in CODES})["variables"]["35"]["previous_24h_total"] is None
    print("Time support, distance and missing-as-null PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:selftest()
    else:
        d=run(a.private_archive);a.out.write_bytes(canon(d));print(d["status"],d["requests"],d["bytes_received"],d.get("error",""))
        raise SystemExit(0 if d["status"]=="REAL_STATION_CONTEXT" else 2)
