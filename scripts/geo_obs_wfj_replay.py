#!/usr/bin/env python3
"""Independent observed-forcing WFJ conditional replay, with explicit missing-data gate."""
import argparse,io,json,math,subprocess,zipfile
from pathlib import Path
from datetime import datetime,timedelta,timezone
from urllib.request import Request,urlopen
from urllib.parse import urlsplit,quote
from xml.etree import ElementTree as ET
from geo_obs_wfj_mod import parse,URLS
from geo_obs_h11_hydraulic_skin import step
from geo_obs_h11_mass_exchange import totals
from alp_surface_energy import CI
from geo_obs_spatial_operator import canonical,sha

FIRST_ARTIFACT=17338061563
FIRST_ZIP="dfe6c36b121f7c2ed1f9910fcfac8effc9f3ba1d327a01010c33cad1ce5438d5"
FIRST_RECEIPT="7caec8452ed314af877067fd8a0dc80e2fadd952d2d0173326d6d426d3fe0ab5"
HOST="zhc-c.s3.cloud.switch.ch"
PREFIX="10.16904_1/data/wfj_mod/"
BUCKET="https://"+HOST+"/envidat-doi/"
CATALOGUE=BUCKET+"?list-type=2&prefix="+quote(PREFIX,safe="")
SIZES={"wfj_optimaldataset_v7.smet":35666937,"iowfjref.ini":2490,"wfj2.sno":1095}
START=datetime(2016,5,1,9)
HOURS=3
NEEDED=("TA","RH","VW","ISWR","ILWR","PSUM","HS")
SCENARIOS={"ALL_SNOW":1.,"MIXED_50":.5,"ALL_RAIN":0.}

def restore_first(out):
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{FIRST_ARTIFACT}/zip"],capture_output=True,check=True,timeout=60).stdout
    if len(raw)!=610458 or sha(raw)!=FIRST_ZIP:raise ValueError("first archive")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(set(z.namelist()))!=len(z.namelist()):raise ValueError("CRC")
        b=z.read("geo-obs-wfj-mod/receipt.json");d=json.loads(b);h=d.pop("sha256_receipt")
        if h!=FIRST_RECEIPT or sha(canonical(d))!=h:raise ValueError("receipt")
        meta=z.read("geo-obs-wfj-mod/datacite.json")
        if sha(meta)!=d["metadata_sha256"]:raise ValueError("metadata")
        q=json.loads(meta)["data"];assert q["id"]=="10.16904/1"
        text=" ".join(x["description"] for x in q["attributes"]["descriptions"])
        if BUCKET not in text or PREFIX.rstrip("/") not in text:raise ValueError("not documented bucket")
        for name,url in URLS.items():
            if url not in text or str(SIZES[name]) not in text:raise ValueError("source resource")
        (out/"first-rejected-receipt.json").write_bytes(b);(out/"datacite.json").write_bytes(meta)
        (out/"LICENSE.txt").write_bytes(z.read("geo-obs-wfj-mod/LICENSE.txt"))
    return sha(meta)

def public_get(url,cap):
    if urlsplit(url).hostname!=HOST:raise ValueError("unapproved host")
    with urlopen(Request(url,headers={"User-Agent":"MeteoPortinatx research","Accept-Encoding":"identity"}),timeout=45) as r:
        if urlsplit(r.geturl()).hostname!=HOST:raise ValueError("redirect host")
        raw=r.read(cap+1)
    if len(raw)>cap:raise ValueError("byte cap")
    return raw

def catalogue(raw):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise ValueError("XML limits")
    root=ET.fromstring(raw);ns={"s":"http://s3.amazonaws.com/doc/2006-03-01/"}
    if root.tag!="{"+ns["s"]+"}ListBucketResult":raise ValueError("not S3 catalogue")
    if root.findtext("s:IsTruncated",namespaces=ns)!="false":raise ValueError("truncated listing")
    rows={}
    for x in root.findall("s:Contents",ns):
        k=x.findtext("s:Key",namespaces=ns);size=int(x.findtext("s:Size",namespaces=ns))
        if not k.startswith(PREFIX):raise ValueError("outside documented prefix")
        name=k.rsplit("/",1)[-1].lower()
        if name in SIZES and size==SIZES[name]:
            if name in rows:raise ValueError("ambiguous candidate")
            rows[name]={"key":k,"size":size,"etag":x.findtext("s:ETag",namespaces=ns)}
    return rows

def units(head,fields):
    out=[]
    for key,default in (("units_multiplier",1.),("units_offset",0.)):
        if key not in head:out.append([default]*len(fields));continue
        v=[float(x) for x in head[key].split(";")[0].split()]
        if len(v)==len(fields)-1 and fields[0]=="timestamp":v=[default]+v
        if len(v)!=len(fields) or not all(math.isfinite(x) for x in v):raise ValueError("unit vector")
        out.append(v)
    return out

def source_window(raw,start=START):
    head,fields,rows=parse(raw)
    if fields[0]!="timestamp" or not set(NEEDED)<=set(fields):raise ValueError("missing standard fields")
    if float(head["tz"].split(";")[0])!=1:raise ValueError("timezone not fixed UTC+1")
    mult,off=units(head,fields);nodata=float(head["nodata"].split(";")[0]);end=start+timedelta(hours=HOURS)
    out=[]
    for row in rows:
        t=datetime.fromisoformat(row[0])
        if t.tzinfo is not None:raise ValueError("expected local SMET time")
        if start<=t<=end:
            vals={}
            for i,k in enumerate(fields[1:],1):
                v=float(row[i]);vals[k]=None if v==nodata else v*mult[i]+off[i]
            out.append({"time":t,"values":vals})
    if not out or out[0]["time"]!=start or out[-1]["time"]!=end:raise ValueError("window missing")
    if any((b["time"]-a["time"]).total_seconds()!=1800 for a,b in zip(out,out[1:])):raise ValueError("not contiguous half-hour support")
    if any(any(x["values"][k] is None or not math.isfinite(x["values"][k]) for k in NEEDED) for x in out):raise ValueError("missing forcing")
    return head,out

def forcing(v,alt):
    t=v["TA"]-273.15;rh=v["RH"]
    if not -50<=t<=40 or not 0<rh<=1 or not 0<=v["VW"]<=80:raise ValueError("atmospheric domain")
    e=rh*611.2*math.exp(17.67*t/(t+243.5));q=math.log(e/611.2);td=243.5*q/(17.67-q)
    p=v.get("P");pressure=p/100 if p is not None and 20000<=p<=110000 else 1013.25*(1-2.25577e-5*alt)**5.2559
    return {"air_c":t,"dewpoint_c":td,"wind_ms":v["VW"],"pressure_hpa":pressure}

def replay(raw,start=START):
    head,records=source_window(raw,start);alt=float(head["altitude"].split(";")[0]);h=records[0]["values"]["HS"]
    if not .1<=h<=5:raise ValueError("unsupported initial HS")
    initial=[{"mass_kg_m2":300*h*f,"depth_m":h*f,"conductivity_w_m_k":k,"enthalpy_j_m2":-300*h*f*CI*5} for f,k in ((.25,.2),(.75,.3))]
    out=[]
    for mode,fs in SCENARIOS.items():
        layers=initial;elapsed=0;runoff=[];energy=[];mass=[];snap=[];status="COMPLETE"
        for a,b in zip(records,records[1:]):
            va,vb=a["values"],b["values"]
            if vb["PSUM"]<0:raise ValueError("negative precipitation")
            fa,fb=forcing(va,alt),forcing(vb,alt)
            for s in range(0,1800,60):
                f=(s+30)/1800
                met={k:fa[k]+(fb[k]-fa[k])*f for k in fa}
                sw=va["ISWR"]+(vb["ISWR"]-va["ISWR"])*f;lw=va["ILWR"]+(vb["ILWR"]-va["ILWR"])*f
                if min(sw,lw)<0 or not max(sw,lw)<=1600:raise ValueError("radiative domain")
                p=vb["PSUM"]*60/1800
                x=step(layers,met,sw,lw,p*fs,p*(1-fs),60)
                if x["status"]!="COMPLETE":status=x["status"];break
                layers=x["layers"];elapsed+=60;runoff.append(x["runoff"]);energy.append(x["external_j_m2"]);mass.append(x["vapor"]+x["snow"]+x["rain"]-x["runoff"])
            if status!="COMPLETE":break
            snap.append({"elapsed_seconds":elapsed,"model_HS_m":math.fsum(x["depth_m"] for x in layers),"model_runoff_mm":math.fsum(runoff)})
        m,e=totals(layers);m0,e0=totals(initial);mr=m-m0-math.fsum(mass);er=e-e0-math.fsum(energy)
        if abs(mr)>1e-8 or abs(er)>1e-5:raise ArithmeticError("WFJ closure")
        last=records[-1]["values"];final=math.fsum(x["depth_m"] for x in layers) if status=="COMPLETE" else None
        out.append({"scenario":mode,"status":status,"elapsed_seconds":elapsed,"initial_HS_m":h,"final_HS_m":final,"simulated_runoff_mm":math.fsum(runoff) if final is not None else None,
            "mass_residual_kg_m2":mr,"energy_residual_j_m2":er,"observed_final_HS_m":last["HS"],
            "descriptive_HS_error_m":final-last["HS"] if final is not None else None,
            "persistence_HS_error_m":h-last["HS"],"snapshots":snap,"last_supported_layers":layers})
    return {"status":"CONDITIONAL_OBSERVED_FORCING_REPLAY","fixed_window_local_utc_plus1":[start.isoformat(),(start+timedelta(hours=HOURS)).isoformat()],
        "initialization":"OBSERVED_HS_ONLY; prescribed density300/T-5/dry two layers", "source_fields":list(records[0]["values"]),"source_civil_rows":[{"utc":x["time"].replace(tzinfo=timezone(timedelta(hours=1))).astimezone(timezone.utc).isoformat(),"values":x["values"]} for x in records],
        "rows":out,"lysimeter_score":None,"physical_validation":False,
        "limitations":["SMET standard PSUM interpreted as end-labelled half-hour sum; explicit phase scenarios, linear atmospheric and radiative interpolation; pressure standard-atmosphere if missing.",
            "No tuning against end HS, source SNO not used as measured state at this date. Conditional model diagnostics, not paired independent runoff skill; lysimeter field unit/support not verified."]}

def run(out):
    out.mkdir(exist_ok=False);meta=restore_first(out);files=[];benchmark={"status":"UNKNOWN_SOURCE_UNAVAILABLE"}
    try:
        raw=public_get(CATALOGUE,2_000_000);(out/"catalogue.xml").write_bytes(raw);entries=catalogue(raw)
        cat={"status":"CAPTURED","sha256":sha(raw),"entries":entries}
    except Exception as exc:
        entries={};cat={"status":"UNKNOWN","error_type":type(exc).__name__,"reason":str(exc)[:180],"http_status":getattr(exc,"code",None)}
    for name in SIZES:
        row={"name":name,"status":"UNKNOWN"}
        if name in entries:
            q=entries[name];url=BUCKET+quote(q["key"],safe="/")
            try:
                raw=public_get(url,SIZES[name]);assert len(raw)==SIZES[name]
                (out/name).write_bytes(raw);row.update(status="CAPTURED",url=url,bytes=len(raw),sha256=sha(raw))
                if name.endswith(".smet"):
                    try:benchmark=replay(raw)
                    except (ValueError,TypeError,KeyError) as exc:benchmark={"status":"REPLAY_INPUT_REJECTED","reason":str(exc)}
            except Exception as exc:row.update(error_type=type(exc).__name__,reason=str(exc)[:180],http_status=getattr(exc,"code",None))
        files.append(row)
    d={"schema":"geo-obs-wfj-mod-catalogue-replay/0.1","first_receipt_sha256":FIRST_RECEIPT,"metadata_sha256":meta,"catalogue":cat,"files":files,"benchmark":benchmark,
        "operational":False,"physical_validation":False,"ledger_eligible":False}
    d["sha256_receipt"]=sha(canonical(d));(out/"receipt.json").write_text(json.dumps(d,allow_nan=False)+"\n")
    print("WFJ catalogue",cat,files,"benchmark",benchmark.get("status"),benchmark.get("reason"),[{k:v for k,v in x.items() if k not in ("snapshots","last_supported_layers")} for x in benchmark.get("rows",[])])

def self_test():
    h="SMET 1.1 ASCII\n[HEADER]\naltitude = 2540\ntz = 1\nnodata = -999\nfields = timestamp TA RH VW ISWR ILWR PSUM HS\n[DATA]\n"
    rows="\n".join(f"{(START+timedelta(minutes=30*i)).isoformat(timespec='minutes')} 268.15 0.8 2 100 250 0 0.8" for i in range(7))
    d=replay((h+rows).encode());assert len(d["rows"])==3 and all(x["status"]=="COMPLETE" for x in d["rows"])

def frozen(out,archive=None):
    raw=Path(archive).read_bytes() if archive else subprocess.run(["gh","api","repos/bionic0x/meteoportinatx/actions/artifacts/17337384514/zip"],capture_output=True,check=True,timeout=120).stdout
    if len(raw)!=9848350 or sha(raw)!="eafd4e67507e4010fe64072119374785ea2e5d0176bf366a3b87bf610df902f0":
        raise ValueError("frozen followup ZIP identity")
    prefix="geo-obs-wfj-followup/"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(set(z.namelist()))!=len(z.namelist()):raise ValueError("CRC")
        d=json.loads(z.read(prefix+"receipt.json"));h=d.pop("sha256_receipt")
        if h!="a473fa362dd6b7c9c02ede567d068c9a0dc0d34c815e594c442429416158c38a" or sha(canonical(d))!=h:raise ValueError("receipt identity")
        prior=json.loads(z.read(prefix+"first-rejected-receipt.json"));hh=prior.pop("sha256_receipt")
        if hh!=FIRST_RECEIPT or sha(canonical(prior))!=hh:raise ValueError("prior receipt")
        meta=z.read(prefix+"datacite.json");cat=z.read(prefix+"catalogue.xml")
        if sha(meta)!=d["metadata_sha256"] or sha(cat)!=d["catalogue"]["sha256"] or catalogue(cat)!=d["catalogue"]["entries"]:raise ValueError("catalogue identity")
        b=z.read(prefix+"wfj_optimaldataset_v7.smet")
        if len(b)!=35666937 or sha(b)!="cd22c6a1bf8d4c72e8671a54bef66d0255877c155c20cbe9fffa61cbbbeaa2e0":raise ValueError("SMET source")
        if not any(x["name"]=="wfj_optimaldataset_v7.smet" and x["sha256"]==sha(b) for x in d["files"]):raise ValueError("source receipt")
        benchmark=replay(b)
        if benchmark!=d["benchmark"]:raise ValueError("conditional replay differs")
        header,fields,rows=parse(b)
        notes=b.split(b"[DATA]",1)[0].decode("utf-8-sig")
        for token in ("Version: 7","time zone UTC+1","LYSI     : snow lysimeter, measured snowpack runoff (mm w.e.)","SWE_M    : snow water equivalent"):
            if token not in notes:raise ValueError("source semantic header")
        if len(rows)!=365664 or rows[0][0]!="1996-09-01T01:00" or rows[-1][0]!="2017-07-11T00:30":raise ValueError("source inventory")
        vals=[x["values"]["LYSI"] for x in benchmark["source_civil_rows"]]
        result={"schema":"geo-obs-wfj-frozen-replay/0.1","source_zip_sha256":sha(raw),"source_receipt_sha256":h,"source_smet_sha256":sha(b),"source_records":len(rows),
                "source_first_local":rows[0][0],"source_last_local":rows[-1][0],"source_fields":fields,"timezone":header["tz"],
                "benchmark":benchmark,"lysimeter_source_unit":"mm water equivalent","lysimeter_raw_window_values":vals,
                "all_lysimeter_samples_zero":all(v==0 for v in vals),"lysimeter_skill":"UNKNOWN_NO_POSITIVE_EVENT_AND_SUPPORT_NOT_CERTIFIED",
                "operational":False,"physical_validation":False,"ledger_eligible":False,
                "limitations":["Exact source header verifies LYSI units and UTC+1, but accumulation support must be checked against cited methods before scoring nonzero drainage.",
                  "Zero LYSI samples in a three-hour conditional pilot do not validate runoff; persistence outperforms all three modeled final HS values. No source SWE_M in initial window, no current observed initialization."]}
    result["sha256_receipt"]=sha(canonical(result))
    out.mkdir(exist_ok=False);(out/"receipt.json").write_text(json.dumps(result,allow_nan=False)+"\n")
    print("Frozen WFJ source/replay verified",len(rows),result["all_lysimeter_samples_zero"],result["lysimeter_skill"])

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");p.add_argument("--frozen",action="store_true");p.add_argument("--archive",type=Path);a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    if a.frozen:frozen(a.out,a.archive)
    else:run(a.out)
if __name__=="__main__":main()
