"""Bounded public original acquisition. No auth, no retries, no model or observation substitution."""
import argparse
import collections
import datetime as dt
import hashlib
import json
import math
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

XEMA="https://analisi.transparenciacatalunya.cat/resource/nzvn-apee.json"
STATIONS={"YN":1029,"VS":2245}
YEARS=(2023,2024,2025)
CAP=12_000_000
STOP=False

def sha(raw):return hashlib.sha256(raw).hexdigest()

def acquire(url,out,report,name,cap=CAP,checksum=None):
    global STOP
    row={"url":url,"status":"UNKNOWN"};report[name]=row
    if STOP:
        row["status"]="RATE_LIMIT_STOP";return None
    try:
        time.sleep(2)
        with urlopen(Request(url,headers={"User-Agent":"MeteoPortinatx research, bounded public access"}),timeout=45) as response:
            dest=urlsplit(response.geturl())
            if dest.scheme!="https" or dest.username or dest.password:raise ValueError("unexpected redirect")
            raw=response.read(cap+1)
            if not raw or len(raw)>cap:raise ValueError("response cap")
            row.update(final_url=response.geturl(),http=response.status,bytes=len(raw),sha256=sha(raw))
        if checksum:
            if not checksum.startswith("md5:") or hashlib.md5(raw).hexdigest()!=checksum[4:]:raise ValueError("provider checksum mismatch or unknown algorithm")
            row["provider_checksum_verified"]=True
        p=out/name
        with p.open("xb") as f:f.write(raw)
        if sha(p.read_bytes())!=row["sha256"]:raise ValueError("readback")
        row.update(status="RAW_CAPTURED",file=name)
        return raw
    except Exception as e:
        row.update(error_type=type(e).__name__,http_error=getattr(e,"code",None),reason=str(e)[:160])
        if getattr(e,"code",None)==429:STOP=True
        return None

def es(t):return 6.112*math.exp(17.62*t/(243.12+t))
def wetbulb(t,rh,p):
    e=es(t)*rh/100;lo=max(-80.,t-70);hi=t
    for _ in range(32):
        m=(lo+hi)/2
        if es(m)-.00066*(1+.00115*m)*p*(t-m)>e:hi=m
        else:lo=m
    return (lo+hi)/2

def reduce(rows,station,year):
    a=dt.datetime(year,1,1);b=dt.datetime(year+1,1,1);step=dt.timedelta(minutes=30)
    if not isinstance(rows,list) or len(rows)>=40000:raise ValueError("truncation or response type")
    g=collections.defaultdict(list)
    for x in rows:
        t=dt.datetime.fromisoformat(x["data_lectura"])
        c=x["codi_variable"]
        if x["codi_estacio"]!=station or c not in ("32","33") or x["codi_base"]!="SH" or not a<=t<b or (t-a)%step:raise ValueError("support identity")
        g[t,c].append(x)
    q=collections.defaultdict(dict);reject=collections.Counter()
    for (t,c),xs in g.items():
        if len(xs)!=1 or xs[0]["codi_estat"]!="V":reject["duplicate_or_not_V"]+=1;continue
        try:v=float(xs[0]["valor_lectura"])
        except (ValueError,TypeError):reject["not_numeric"]+=1;continue
        if not math.isfinite(v) or not (-60<=v<=40 if c=="32" else 0<v<=100):reject["range"]+=1;continue
        q[t][c]=v
    p=1013.25*(1-2.25577e-5*STATIONS[station])**5.25588
    vals={t:wetbulb(v["32"],v["33"],p) for t,v in q.items() if set(v)=={"32","33"}}
    n=int((b-a).total_seconds()/3600);hours=[a+dt.timedelta(hours=i) for i in range(n)]
    pairs={t:max(vals[t],vals[t+step]) for t in hours if t in vals and t+step in vals}
    report={"native_records":len(rows),"valid_halfhour_pairs":len(vals),"planned_hours":n,"known_hour_pairs":len(pairs),"coverage":len(pairs)/n,"estimated_pressure_hpa":p,"rejections":dict(reject),"scenarios":{},"monthly":[]}
    def stats(hh):
        known=sum(t in pairs for t in hh);result={"planned":len(hh),"known":known,"coverage":known/len(hh),"thresholds":{}}
        for threshold in (-2,-4,-6):
            for d in (0,1,2,3):
                run=0;runs=[]
                for t in hh:
                    if t in pairs and pairs[t]+d<=threshold:run+=1
                    elif run:runs.append(run);run=0
                if run:runs.append(run)
                result["thresholds"][f"{threshold}/{d}"]={"eligible_pairs":sum(runs),"pairs_in_runs_ge4":sum(x for x in runs if x>=4),"runs_ge4":sum(x>=4 for x in runs)}
        return result
    report["scenarios"]=stats(hours)
    for month in range(1,13):
        row=stats([t for t in hours if t.month==month]);row["month"]=month;report["monthly"].append(row)
    return report

def zenodo(id,out,rec,cap):
    raw=acquire(f"https://zenodo.org/api/records/{id}",out,rec,f"zenodo-{id}-metadata.json",2_000_000)
    if raw is None:return
    try:
        obj=json.loads(raw);assert int(obj["id"])==id
        files=obj.get("files",[])
        rec[f"zenodo-{id}-metadata.json"]["inventory"]=[{k:x.get(k) for k in ("key","size","checksum")} for x in files]
        remaining=cap
        for i,x in enumerate(files):
            size=x.get("size");url=x.get("links",{}).get("self");checksum=x.get("checksum")
            if type(size)!=int or not 0<size<=remaining or not url or urlsplit(url).hostname!="zenodo.org" or not checksum:continue
            ext=Path(x["key"]).suffix.lower()
            if ext not in (".zip",".gz",".tar",".csv",".xlsx",".txt",".pdf",".nc",".dat",".json",".tgz"):continue
            name=f"zenodo-{id}-{i:02d}{ext}"
            got=acquire(url,out,rec,name,size,checksum)
            if got is not None:
                if len(got)!=size:raise ValueError("file size mismatch")
                remaining-=size;rec[name]["native_key"]=x["key"]
    except Exception as e:
        rec[f"zenodo-{id}-metadata.json"]["inventory_error"]=type(e).__name__

def main(out):
    out.mkdir(parents=True,exist_ok=False);rec={};report={"scope":"historical observational candidates, no operational forecast/production/skill","sources":rec,"xema":{}}
    # Metadata from official variable catalogue; require exact unit mapping.
    url="https://analisi.transparenciacatalunya.cat/resource/4fb2-n3yi.json?"+urlencode({"$limit":5000})
    m=acquire(url,out,rec,"xema-variables.json",3_000_000);units=False
    if m:
        try:
            q={str(x["codi_variable"]):x for x in json.loads(m)};units=q["32"]["unitat"]=="°C" and q["33"]["unitat"]=="%"
        except Exception:pass
    report["xema_units_verified"]=units
    for station in STATIONS:
        for year in YEARS:
            name=f"xema-{station}-{year}.json"
            query={"$select":"codi_estacio,codi_variable,data_lectura,valor_lectura,codi_estat,codi_base","$where":f"codi_estacio='{station}' AND codi_variable in ('32','33') AND codi_base='SH' AND data_lectura >= '{year}-01-01T00:00:00' AND data_lectura < '{year+1}-01-01T00:00:00'","$order":"data_lectura,codi_variable","$limit":40000}
            raw=acquire(XEMA+"?"+urlencode(query),out,rec,name)
            if raw is None:continue
            try:
                if not units:raise ValueError("metadata units unverified")
                report["xema"][name]=reduce(json.loads(raw),station,year)
            except Exception as e:rec[name]["analysis_error"]=str(e)[:160]
    zenodo(7969515,out,rec,40_000_000)
    zenodo(7687821,out,rec,80_000_000)
    acquire("https://doi.org/10.1594/PANGAEA.874272?format=textfile",out,rec,"col-de-porte-impurities.tsv",3_000_000)
    acquire("https://store.pangaea.de/Publications/Dumont-etal_2017/Calibrated_snow_surface_albedo.nc",out,rec,"col-de-porte-albedo.nc",15_000_000)
    acquire("https://doi.org/10.25326/37",out,rec,"aeris-s2m-landing.html",1_000_000)
    acquire("https://www.saihebro.com/datos/graficas",out,rec,"erhin-authorized-historical-portal.html",2_000_000)
    report["limits"]="XEMA 2023-2025 annual denominators, not 30-year normal; estimated pressure, source V flags, no wind, no plant telemetry, no survival claim. Dust mass not optical forcing; Zenodo sources not compiled. Raw bytes retained even if not scientifically parsed. AERIS/ERHIN HTML not native series."
    (out/"manifest.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v.get("status") for k,v in rec.items()}))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);main(p.parse_args().out)
