#!/usr/bin/env python3
"""Same-cycle sflux companion fields; exact frozen index ranges, no replacement cycle."""
import argparse,json,math,time
from pathlib import Path
from geo_obs_gfs_sflux_ranges import fetch,section3
from geo_obs_radiation_catalogue_followup import restore_followup
from geo_obs_spatial_operator import canonical,sha
from geo_obs_gfs_gaussian_slope import GRID

# Instantaneous near-surface forcing and nested average fluxes.
FIELDS={"pressure":("PRES","surface",0,3,0,"instant","Pa"),
 "air":("TMP","2 m above ground",0,0,0,"instant","K"),
 "humidity":("SPFH","2 m above ground",0,1,0,"instant","kg kg**-1"),
 "u":("UGRD","10 m above ground",0,2,2,"instant","m s**-1"),
 "v":("VGRD","10 m above ground",0,2,3,"instant","m s**-1"),
 "frozen":("CPOFP","surface",0,1,39,"instant","%"),
 "lw":("DLWRF","surface",0,5,192,"avg","W m**-2"),
 "prate":("PRATE","surface",0,1,7,"avg","kg m**-2 s**-1")}
LEADS=(15,18)
CAP=12_000_000

def selected(raw,h):
    rows=[x.split(":") for x in raw.decode("ascii").splitlines() if x.strip()]
    offsets=sorted({int(x[1]) for x in rows});out={}
    for name,(field,level,*_,kind,unit) in FIELDS.items():
        wanted=f"{h} hour fcst" if kind=="instant" else f"12-{h} hour ave fcst"
        matches=[x for x in rows if len(x)>=7 and x[2:6]==["d=2026121918",field,level,wanted]]
        if len(matches)!=1:raise ValueError("ambiguous/missing exact index "+name)
        lo=int(matches[0][1]);i=offsets.index(lo)
        if i+1==len(offsets):raise ValueError("open-ended range")
        hi=offsets[i+1]-1
        if not 16<=hi-lo+1<=CAP:raise ValueError("range cap")
        out[name]=(lo,hi)
    return out

def decode(raw,name,h):
    import eccodes as ec
    import numpy as np
    field,level,discipline,cat,num,kind,unit=FIELDS[name]
    if section3(raw)!=GRID:raise ValueError("different source grid")
    gid=ec.codes_new_from_message(raw)
    try:
        keys=("centre","dataDate","dataTime","discipline","parameterCategory","parameterNumber","typeOfLevel","level","stepType","stepUnits","startStep","endStep","units","Ni","Nj","gridType","iScansNegatively","jScansPositively","jPointsAreConsecutive","alternativeRowScanning")
        m={k:ec.codes_get(gid,k) for k in keys}
        levtype,lev=("surface",0) if level=="surface" else ("heightAboveGround",int(level.split()[0]))
        if (m["centre"],m["dataDate"],m["dataTime"],m["discipline"],m["parameterCategory"],m["parameterNumber"],m["typeOfLevel"],m["level"],m["stepType"],m["stepUnits"],m["startStep"],m["endStep"],m["gridType"],m["Ni"],m["Nj"])!=("kwbc",20261219,1800,discipline,cat,num,levtype,lev,kind,1,h if kind=="instant" else 12,h,"regular_gg",3072,1536):
            raise ValueError("metadata identity "+str(m))
        if m["units"].replace(" ","")!=unit.replace(" ",""):raise ValueError("units "+m["units"])
        if any(m[k] for k in ("iScansNegatively","jScansPositively","jPointsAreConsecutive","alternativeRowScanning")):raise ValueError("scan order")
        lat=np.asarray(ec.codes_get_array(gid,"distinctLatitudes"));lon=np.asarray(ec.codes_get_array(gid,"distinctLongitudes"))
        if lat.shape!=(1536,) or lon.shape!=(3072,) or not np.all(np.diff(lat)<0) or not np.all(np.diff(lon)>0):raise ValueError("axes")
        val=np.asarray(ec.codes_get_values(gid)).reshape(1536,3072)
        samples=[]
        for i in np.flatnonzero((lat>41.8)&(lat<43.2)):
            for j in np.flatnonzero((lon>.8)&(lon<3.2)):
                v=float(val[i,j])
                if not math.isfinite(v):raise ValueError("nonfinite")
                samples.append({"ij":[int(i),int(j)],"lat":float(lat[i]),"lon":float(lon[j]),"value":v})
        return {"metadata":m,"samples":samples,"quantization_step":2.**ec.codes_get(gid,"binaryScaleFactor")*10.**(-ec.codes_get(gid,"decimalScaleFactor"))}
    finally:ec.codes_release(gid)

def assemble(rows):
    if len(rows)!=16 or any(x["status"]!="DECODED" for x in rows):return []
    data={(x["name"],x["lead"]):{tuple(v["ij"]):v for v in x["samples"]} for x in rows}
    keys=set(data["air",15])
    if any(set(x)!=keys for x in data.values()):raise ValueError("node inventory")
    out=[]
    for ij in sorted(keys):
        coords={(v[ij]["lat"],v[ij]["lon"]) for v in data.values()}
        if len(coords)!=1:raise ValueError("different nodes")
        ends=[]
        for h in LEADS:
            v={k:data[k,h][ij]["value"] for k in FIELDS if k not in ("lw","prate")}
            if not (20000<=v["pressure"]<=110000 and 173<=v["air"]<=333 and 0<v["humidity"]<.1):raise ValueError("thermodynamic domain")
            e=v["humidity"]*v["pressure"]/(.622+.378*v["humidity"])
            q=math.log(e/611.2);td=243.5*q/(17.67-q)
            ends.append({"lead_h":h,"air_c":v["air"]-273.15,"dewpoint_c":td,"pressure_hpa":v["pressure"]/100,"u_ms":v["u"],"v_ms":v["v"],"frozen_percent_raw":v["frozen"],"frozen_percent_instant":v["frozen"] if 0<=v["frozen"]<=100 else None,"frozen_percent_status":"PERCENT_AVAILABLE" if 0<=v["frozen"]<=100 else "NEGATIVE_OR_INVALID_CODE"})
        lw=2*data["lw",18][ij]["value"]-data["lw",15][ij]["value"]
        pr=10800*(2*data["prate",18][ij]["value"]-data["prate",15][ij]["value"])
        # CPOFP instantaneous is NOT an interval precipitation-mass fraction.
        ok=0<=lw<=1600 and pr>=0 and all(x["dewpoint_c"]<=x["air_c"]+.1 for x in ends)
        out.append({"ij":ij,"latlon":list(coords.pop()),"endpoints":ends,"lw_mean_w_m2":lw if ok else None,"precip_total_kg_m2":pr if ok else None,"snow_kg_m2":None,"rain_kg_m2":None,"status":"PHASE_UNKNOWN" if ok else "DOMAIN_REJECTED"})
    return out

def run(out):
    out.mkdir(exist_ok=False);idx=out/"pinned-indices";restore_followup(idx);rows=[];stop=False
    for h in LEADS:
        p=idx/f"gfs-sflux-{h:03d}.idx"
        for name,(lo,hi) in selected(p.read_bytes(),h).items():
            url=f"https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod/gfs.20261219/18/atmos/gfs.t18z.sfluxgrbf{h:03d}.grib2"
            row={"name":name,"lead":h,"url":url,"range":[lo,hi],"index_sha256":sha(p.read_bytes()),"status":"UNKNOWN"}
            if stop:row["status"]="NOT_ATTEMPTED_AFTER_RATE_LIMIT"
            else:
                try:
                    if rows:time.sleep(10)
                    raw,headers=fetch(url,lo,hi)
                    f=f"{h}-{name}.grib2";(out/f).write_bytes(raw)
                    row.update(file=f,sha256=sha(raw),bytes=len(raw),**headers)
                    row.update(**decode(raw,name,h));row["status"]="DECODED"
                except Exception as exc:
                    row.update(error_type=type(exc).__name__,reason=str(exc)[:400],http_status=getattr(exc,"code",None))
                    if row["http_status"]==429:stop=True
            rows.append(row)
    d={"schema":"geo-obs-gfs-sflux-companion/0.1","cycle":"2026-12-19T18:00:00Z","target_window_utc":["2026-12-20T09:00:00Z","2026-12-20T12:00:00Z"],"rows":rows,"nodes":assemble(rows),"grid_sha256":GRID,
        "operational":False,"physical_validation":False,"ledger_eligible":False,"limitations":["Instantaneous CPOFP cannot determine integrated snow/rain mass. No phase imputation; no full H11 forcing admission until interval phase is resolved.","Endpoint interpolation and nested flux means only, no subinterval precipitation timing claim."]}
    d["sha256_receipt"]=sha(canonical(d));(out/"receipt.json").write_text(json.dumps(d,allow_nan=False)+"\n")
    print("GFS companion",[(x["lead"],x["name"],x["status"],x.get("reason")) for x in rows],"nodes",len(d["nodes"]))

def self_test():
    assert assemble([])==[]

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    run(a.out)
if __name__=="__main__":main()
