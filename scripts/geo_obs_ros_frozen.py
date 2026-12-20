#!/usr/bin/env python3
"""Replay preserved GFS and EnviDat originals and reconstruct published event windows."""
import argparse,csv,io,json,math,subprocess,zipfile
from pathlib import Path
from datetime import datetime
from geo_obs_gfs_companion import selected,decode,assemble
from geo_obs_envidat_ros import inventory,WINDOWS,SITES,META_SHA
from geo_obs_spatial_operator import canonical,sha
from geo_obs_h11_skill_gate import score

ARTIFACT=17337211308
ZIP_SHA="6b2c4992a8cd4797a98e3e4eaead2ace003883972d769b3d8148cb16466028c7"
PINS={"geo-obs-gfs-companion":"c7070e642219611b63a47c6db4498be8d1ef6e93a8409ebde3676fc1aeab710b",
      "geo-obs-envidat-ros":"faa0b861151518d0ff44cee86bf17ba0b2970ebe3fe70a473b4e230e974ed0ca"}

def receipt(z,prefix):
    d=json.loads(z.read(prefix+"/receipt.json"));h=d.pop("sha256_receipt")
    if h!=PINS[prefix] or sha(canonical(d))!=h:raise ValueError("original receipt")
    return d

def gfs_replay(z):
    p="geo-obs-gfs-companion/";d=receipt(z,p[:-1]);rows=[]
    for x in d["rows"]:
        idx=z.read(p+f"pinned-indices/gfs-sflux-{x['lead']:03d}.idx")
        if sha(idx)!=x["index_sha256"] or list(selected(idx,x["lead"])[x["name"]])!=x["range"]:raise ValueError("index identity")
        raw=z.read(p+x["file"])
        if sha(raw)!=x["sha256"] or len(raw)!=x["bytes"] or len(raw)!=x["range"][1]-x["range"][0]+1:raise ValueError("source bytes")
        data=decode(raw,x["name"],x["lead"])
        if x["status"]=="DECODED" and any(data[k]!=x[k] for k in data):raise ValueError("original decoded values changed")
        rows.append({"name":x["name"],"lead":x["lead"],"source_sha256":x["sha256"],"status":"DECODED","original_status":x["status"],**data})
    nodes=assemble(rows)
    return {"schema":"geo-obs-gfs-companion-frozen/0.1","source_zip_sha256":ZIP_SHA,"source_receipt_sha256":PINS[p[:-1]],"rows":rows,"nodes":nodes,
        "operational":False,"physical_validation":False,"ledger_eligible":False,"phase":"UNKNOWN","limitations":d["limitations"]}

def parse_csv(raw):
    # Source header has Latin-1 degree symbols. Decode losslessly; verify the exact round trip.
    text=raw.decode("latin-1")
    if text.encode("latin-1")!=raw:raise ValueError("encoding round trip")
    lines=text.splitlines()
    ix=next(i for i,x in enumerate(lines) if x.startswith("DATETIME,"))
    if ix!=6 or not lines[4].startswith("units:"):raise ValueError("source header identity")
    reader=csv.DictReader(lines[ix:]);rows=[]
    for row in reader:
        if None in row or any(v is None for v in row.values()):raise ValueError("ragged CSV")
        # Validate civil date/time, preserve original precision and unknown timezone.
        datetime.fromisoformat(row["DATETIME"])
        rows.append(row)
    return {"columns":reader.fieldnames,"units_raw":lines[4],"source_header":lines[:ix],"encoding":"latin-1","rows":rows}

def number(row,key):
    try:v=float(row[key])
    except (ValueError,TypeError,KeyError):return None
    return v if math.isfinite(v) else None

def event_tables(data):
    out=[]
    for site in SITES:
        for eid,(lo,hi) in WINDOWS.items():
            def win(kind):return [r for r in data[site+"_"+kind+".csv"]["rows"] if lo<=r["DATETIME"][:10]<=hi]
            daily=win("day");met=win("meteo");gnss=sorted(win("gnss"),key=lambda x:x["DATETIME"]);prof=win("prof")
            def summed(rows,key):
                vals=[v for r in rows if (v:=number(r,key)) is not None]
                return {"known":len(vals),"total":math.fsum(vals) if vals else None}
            def select(r,keys):return {"source_timestamp":r["DATETIME"],**{k:number(r,k) for k in keys}}
            good=[r for r in gnss if number(r,"SWE") is not None and number(r,"SWE")>=0]
            ros=[r for r in met if (number(r,"rain") or 0)>0 and (number(r,"HS") or 0)>5]
            # Co-occurrence at native row label, not a proven preceding snow state or accumulation period.
            start=select(good[0],("SWE","HS","LWC")) if good else None
            end=select(good[-1],("SWE","HS","LWC")) if good else None
            out.append({"site":site,"event":eid,"source_civil_window":[lo,hi],"daily_count":len(daily),
                "published_daily_rain_mm":summed(daily,"rain"),"published_daily_snow_mm":summed(daily,"snow"),
                "published_daily_precip_mm":summed(daily,"PSUM"),"meteo_rows":len(met),
                "rain_and_hs_gt5_cooccurrence_rows":len(ros),"cooccurrence_rain_mm_sum":summed(ros,"rain"),
                "gnss_rows":len(gnss),"gnss_valid_swe":len(good),"gnss_first":start,"gnss_last":end,
                "gnss_swe_change_mm":end["SWE"]-start["SWE"] if start and end else None,
                "profile_reference_rows":[select(r,("SWE","HS","LWC","Delta_LWC","Isotherm")) for r in prof],
                "daily_rows":[select(r,("rain","snow","PSUM","T_max","T_min")) for r in daily],
                "gnss_rows_values":[select(r,("SWE","HS","LWC")) for r in good],
                "support":"SOURCE_CIVIL_LABELS_ONLY","h11_prediction":None,"h11_score":None})
    return out

def ros_replay(z):
    p="geo-obs-envidat-ros/";d=receipt(z,p[:-1]);meta=z.read(p+"datacite.json")
    if sha(meta)!=META_SHA:raise ValueError("DOI pin")
    inv=inventory(meta);data={};files=[]
    if {r["name"] for r in d["files"]}!=set(inv):raise ValueError("source inventory")
    for x in d["files"]:
        name=x["name"];raw=z.read(p+name)
        if len(raw)!=inv[name]["declared_bytes"]:raise ValueError("source size")
        q=parse_csv(raw);data[name]=q
        files.append({"name":name,"sha256":sha(raw),"bytes":len(raw),"records":len(q["rows"]),"columns":q["columns"],"units_raw":q["units_raw"],"original_status":x["status"]})
    events=event_tables(data)
    return {"schema":"geo-obs-envidat-ros-frozen/0.1","source_zip_sha256":ZIP_SHA,"source_receipt_sha256":PINS[p[:-1]],"source_doi":"10.16904/envidat.186","inventory_license":"ODbL-1.0","files":files,"events":events,
        "predictive_gate":score([]),"operational":False,"physical_validation":False,"ledger_eligible":False,
        "limitations":["Rain/snow source classification by air temperature threshold 1.1 C, not independent phase observations. Daily labels and high-frequency rows have different supports; no UTC conversion or same-time water-budget claim.",
        "GNSS first/last samples are descriptive within windows, not matched forecast truth or drainage. Full H11 SW/LW/wind/humidity/pressure and layer initialization not supplied by these CSVs. No prediction fabricated."]}

def self_test():
    assert number({"x":"NaN"},"x") is None
    assert number({"x":"0"},"x")==0
    assert score([])["status"]=="UNKNOWN"

def main():
    p=argparse.ArgumentParser();p.add_argument("--archive",type=Path);p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    raw=a.archive.read_bytes() if a.archive else subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ARTIFACT}/zip"],capture_output=True,check=True,timeout=180).stdout
    if len(raw)!=45679069 or sha(raw)!=ZIP_SHA:raise ValueError("original ZIP pin")
    a.out.mkdir(exist_ok=False)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(set(z.namelist()))!=len(z.namelist()):raise ValueError("ZIP CRC")
        for name,d in (("gfs",gfs_replay(z)),("ros",ros_replay(z))):
            d["sha256_receipt"]=sha(canonical(d))
            (a.out/(name+".json")).write_text(json.dumps(d,allow_nan=False)+"\n")
            if name=="gfs":print("Frozen GFS",len(d["rows"]),len(d["nodes"]),{s:sum(x["status"]==s for x in d["nodes"]) for s in set(x["status"] for x in d["nodes"])})
            else:print("Frozen ROS",len(d["files"]),sum(x["records"] for x in d["files"]),[(x["site"],x["event"],x["published_daily_rain_mm"],x["published_daily_snow_mm"],x["gnss_swe_change_mm"]) for x in d["events"]])
if __name__=="__main__":main()
