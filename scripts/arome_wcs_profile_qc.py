"""Reproduce the fixed 26-level WCS profile and warm psychrometric diagnostic."""
import argparse
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import zipfile

from arome_wcs_qc_reconcile import CYCLE, HEIGHTS, STATIONS, coverage_url, decode, pinned, qc
from alp_radiation_preserve import download_original

PROFILE=(17446193783,42833,"d996abcd73e1ad37421fd0dd7a862fbc2dee055f2e4edbcb1d96ec787383c0fa","f304ee61ac53b44bc1b98c2fcdf122ddc23413f49229c05feed1973514eb7441")
PRESSURE=(17447570117,4950,"a42ddcdbd274af9c272122c55162d5ba7c46b2bb7b26d03792b263da530f833f","5a2b35e204e9a8799faa766c7ed34dc37b1c1e8377151ce188f93c80adfc0515")
FIELDS=("t2","tw2","rh2")

def frozen(pin):
    aid,size,h,rh=pin;raw=download_original(aid)
    if len(raw)!=size or sha256(raw).hexdigest()!=h:raise ValueError("ZIP identity")
    z=zipfile.ZipFile(io.BytesIO(raw))
    if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("CRC or duplicate")
    b=z.read("receipt.json")
    if sha256(b).hexdigest()!=rh:raise ValueError("receipt identity")
    d=json.loads(b)
    if d["cycle"]!=CYCLE:raise ValueError("cycle")
    for r in d["rows"]:
        if "file" not in r:continue
        b=z.read(r["file"])
        if len(b)!=r["bytes"] or sha256(b).hexdigest()!=r["sha256"]:raise ValueError("field identity")
    return z,d

def saturation_water(t):
    return .6108*math.exp(17.27*t/(t+237.3))

def wet_bulb_warm(t,rh,p):
    """FAO56 aspirated psychrometer, liquid phase only, p Pa; not MF diagnostic."""
    if not all(math.isfinite(x) for x in (t,rh,p)) or not (0<=t<57 and 0<rh<=100 and 55000<p<110000):return None
    ea=saturation_water(t)*rh/100;gamma=.000662*p/1000
    if ea<saturation_water(0)-gamma*t:return None
    lo,hi=0.,t
    for _ in range(55):
        mid=(lo+hi)/2
        if saturation_water(mid)-gamma*(t-mid)<ea:lo=mid
        else:hi=mid
    return (lo+hi)/2

def compare_errors(values):
    return {"n":len(values),"bias_c":sum(values)/len(values),"mae_c":sum(abs(x) for x in values)/len(values),
            "rmse_c":math.sqrt(sum(x*x for x in values)/len(values)),"max_abs_c":max(abs(x) for x in values)} if values else {"n":0}

def pressure_decode(raw,grid):
    import eccodes as e
    gid=e.codes_new_from_message(raw)
    try:
        g=lambda k:e.codes_get(gid,k)
        n=lambda k:e.codes_get_long(gid,k)
        if (n("edition"),g("centre"),n("discipline"),n("parameterCategory"),n("parameterNumber"),n("typeOfFirstFixedSurface"),n("level"),n("dataDate"),n("dataTime"),n("endStep"),g("stepType"),g("gridType"),n("generatingProcessIdentifier"),g("units"),n("bitmapPresent"))!=(2,"lfpw",0,3,0,1,0,20261220,1200,0,"instant","regular_ll",204,"Pa",0):raise ValueError("pressure metadata")
        step=.01 if grid=="001" else .025
        if any(abs(g(k)-step)>1e-8 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees")):raise ValueError("pressure spacing")
        coords=[(round(float(y),6),round((float(x)+180)%360-180,6)) for y,x in zip(e.codes_get_array(gid,"latitudes"),e.codes_get_array(gid,"longitudes"))]
        values=[float(x) for x in e.codes_get_values(gid)]
        if len(coords)!=len(values) or len(set(coords))!=len(coords) or not all(55000<p<110000 for p in values):raise ValueError("pressure QC")
        return coords,values
    finally:e.codes_release(gid)

def replay():
    fields={}
    z,d=pinned(17443414391)
    with z:
        for r in d["rows"]:
            if r["field"] not in FIELDS:continue
            k=(r["grid"],r["field"],2)
            fields[k]=decode(z.read(r["file"]),*k)
    z,d=frozen(PROFILE)
    with z:
        if d["captured"]!=75 or len(d["rows"])!=75:raise ValueError("profile roster")
        for r in d["rows"]:
            k=(r["grid"],r["field"],r["height_m"])
            if k in fields or k[0]!="0025" or k[2] not in HEIGHTS[1:] or r["url"]!=coverage_url(*k):raise ValueError("profile request")
            fields[k]=decode(z.read(r["file"]),*k)
    expected={(g,f,h) for g,hs in (("001",(2,)),("0025",HEIGHTS)) for h in hs for f in FIELDS}
    if set(fields)!=expected:raise ValueError("full profile roster")
    z,d=frozen(PRESSURE)
    with z:
        if d["captured"]!=2 or len(d["rows"])!=3 or d["p2_description"]["height2"] is not False:raise ValueError("pressure support")
        desc=z.read("0025-p2-description.xml")
        if len(desc)!=d["p2_description"]["bytes"] or sha256(desc).hexdigest()!=d["p2_description"]["sha256"]:raise ValueError("pressure description identity")
        pressure={r["grid"]:pressure_decode(z.read(r["file"]),r["grid"]) for r in d["rows"] if r["field"]=="surface" and r["state"]=="GRIB_CAPTURED"}
    if set(pressure)!={"001","0025"}:raise ValueError("pressure roster")
    records=[];stations=[];comparisons=[]
    for grid,levels in (("001",(2,)),("0025",HEIGHTS)):
        coords=fields[grid,"t2",2]["coords"]
        pc,pv=pressure[grid]
        if pc!=coords:raise ValueError("pressure grid identity")
        nearest={sid:min(range(len(coords)),key=lambda i:(coords[i][0]-st["lat"])**2+((coords[i][1]-st["lon"])*math.cos(math.radians(st["lat"])))**2) for sid,st in STATIONS.items()}
        errors=[]
        for h in levels:
            t,tw,rh=[fields[grid,f,h] for f in FIELDS]
            if any(x["coords"]!=coords for x in (t,tw,rh)):raise ValueError("profile grid identity")
            for i,(a,b,c) in enumerate(zip(t["values"],tw["values"],rh["values"])):
                q=qc(a,b,c,t["packing_step"],tw["packing_step"],rh["packing_step"])
                row={"grid":grid,"height_agl_m":h,"cell":coords[i],"t_c":a-273.15,"tw_c":b-273.15,"rh_raw":c,"qc":q}
                if h==2 and q["state"]=="VALID" and 0<b-273.15<=a-273.15 and 0<c<=100:
                    calculated=wet_bulb_warm(a-273.15,c,pv[i])
                    if calculated is not None:
                        err=calculated-(b-273.15);errors.append(err)
                        row.update({"surface_pressure_pa":pv[i],"tw_psychrometric_c":calculated,"calculated_minus_native_c":err})
                records.append(row)
                for sid,idx in nearest.items():
                    if idx==i:stations.append({"station":sid,**row})
        comparisons.append({"grid":grid,**compare_errors(errors)})
    counts=[]
    for grid in ("001","0025"):
        a=[r for r in records if r["grid"]==grid]
        counts.append({"grid":grid,"triplets":len(a),"valid":sum(r["qc"]["state"]=="VALID" for r in a),"suspect_or_unknown":sum(r["qc"]["state"]!="VALID" for r in a)})
    return {"schema":"arome-wcs-profile-qc/1","cycle":CYCLE,"counts":counts,"comparisons":comparisons,"stations":stations,"records":records,
            "pressure_reference":"surface only; not P2","height_reference":"native AGL only; no geopotential or station height substitution","method":"FAO56 equations 11,15,16 aspirated psychrometer coefficient 0.000662, liquid-phase warm subset only",
            "calibrated":False,"scientific_skill_verified":False,"z2_verified":False}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    d=replay();a.out.mkdir(parents=True,exist_ok=False)
    raw=json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n";(a.out/"receipt.json").write_text(raw)
    print(json.dumps({"counts":d["counts"],"comparisons":d["comparisons"],"receipt_sha256":sha256(raw.encode()).hexdigest()}))
