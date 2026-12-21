"""Strict WCS subset client and offline native-field reconciliation. Research only."""
import argparse
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import tempfile
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
import zipfile

from arome_xema_native_m2 import STATIONS
from arome_hp2_vertical_witness import read_sp2
from alp_radiation_preserve import download_original

BASE="https://public-api.meteofrance.fr/public/arome/1.0/wcs/"
CYCLE="2026-12-20T12:00:00Z"
SUFFIX="___2026-12-20T12.00.00Z"
HEIGHTS=(2,10,20,35,50,75,100,150,200,250,375,500,625,750,875,1000,1125,1250,1375,1500,1750,2000,2250,2500,2750,3000)
FIELDS={"t2":("TEMPERATURE__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND",0,0,"K"),"tw2":("WET_BULB_TEMPERATURE__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND",0,27,"K"),"rh2":("RELATIVE_HUMIDITY__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND",1,1,"%"),"terrain":("GEOMETRIC_HEIGHT__GROUND_OR_WATER_SURFACE",3,6,"m")}
MAX=4*1024*1024
PINS={17443414391:(10457,"6e7d56ee4049b933d3d98737dcdd2da9d6d72c664a5e4a78b33e86288275840d","b4ba83ff4a51404578b11bf76a380b52975a5feeeadf442040cde03f12aeece5"),17444380129:(6124661,"47f94dfdfa87a4ca77ce3f4c595ad59c8b487d2c1c9927d1e57c2a6f80813936","3010329bbe26f1e100551e8883f79d636981260f32dd913c86672e97b75c2c31")}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def coverage_url(grid,field,height,lead=0):
    if grid not in ("001","0025") or field not in FIELDS or type(lead)!=int or not 0<=lead<=6:raise ValueError("fixed request roster")
    levels=HEIGHTS if grid=="0025" else (2,10,20,50,100) if field=="rh2" else (2,)
    if (field=="terrain" and height is not None) or (field!="terrain" and (type(height)!=int or height not in levels)):raise ValueError("height not advertised")
    params=[("service","WCS"),("version","2.0.1"),("coverageid",FIELDS[field][0]+SUFFIX),("subset",f"time({lead*3600})")]
    if height is not None:params.append(("subset",f"height({height})"))
    params.extend([("subset","lat(42.25,42.50)"),("subset","long(1.65,1.95)"),("format","application/wmo-grib")])
    return BASE+"MF-NWP-HIGHRES-AROME-"+grid+"-FRANCE-WCS/GetCoverage?"+urlencode(params)

def fetch_field(key,grid,field,height,lead=0):
    if not isinstance(key,str) or not key.strip():raise ValueError("missing credential")
    url=coverage_url(grid,field,height,lead)
    req=Request(url,headers={"apikey":key,"Accept":"application/octet-stream","User-Agent":"MeteoPortinatx WCS research/1"})
    with build_opener(NoRedirect()).open(req,timeout=60) as res:raw=res.read(MAX+1)
    if len(raw)>MAX or len(raw)<20 or raw[:4]!=b"GRIB" or raw[7]!=2 or raw[-4:]!=b"7777" or int.from_bytes(raw[8:16],"big")!=len(raw) or key.encode() in raw:raise ValueError("invalid bounded GRIB")
    return raw

def qc(t,tw,rh,t_step,tw_step,rh_step):
    if not all(type(v) in (float,int) and math.isfinite(v) for v in (t,tw,rh,t_step,tw_step,rh_step)) or not (180<t<330 and 180<tw<330 and min(t_step,tw_step,rh_step)>0):
        return {"state":"UNKNOWN","reason":"INVALID_VALUE","rh_qc":None,"tw_qc_k":None}
    rh_tol=rh_step/2+1e-5
    tw_tol=(t_step+tw_step)/2+1e-4
    if not -rh_tol<=rh<=100+rh_tol:return {"state":"UNKNOWN","reason":"RH_OUTSIDE_QUANTIZATION","rh_qc":None,"tw_qc_k":None}
    rh_qc=max(0,min(100,rh))
    if tw-t>tw_tol:return {"state":"SUSPECT","reason":"TW_ABOVE_T","rh_qc":rh_qc,"tw_qc_k":None}
    flags=[]
    if rh_qc!=rh:flags.append("RH_QUANTIZATION_CLIP")
    if tw>t:flags.append("TW_QUANTIZATION_CLIP")
    return {"state":"VALID","flags":flags,"rh_qc":rh_qc,"tw_qc_k":min(t,tw)}

def pinned(artifact):
    raw=download_original(artifact);size,h,rh=PINS[artifact]
    if len(raw)!=size or sha256(raw).hexdigest()!=h:raise ValueError("ZIP identity")
    z=zipfile.ZipFile(io.BytesIO(raw))
    if z.testzip() is not None:raise ValueError("CRC")
    b=z.read("receipt.json")
    if sha256(b).hexdigest()!=rh:raise ValueError("receipt identity")
    d=json.loads(b)
    rows=d.get("rows",d.get("fields"))
    for r in rows:
        b=z.read(r.get("file",r.get("filename")))
        if len(b)!=r["bytes"] or sha256(b).hexdigest()!=r["sha256"]:raise ValueError("message identity")
    return z,d

def decode(raw,grid,field,height,lead=0):
    import eccodes as e
    gid=e.codes_new_from_message(raw)
    try:
        g=lambda k:e.codes_get(gid,k)
        n=lambda k:e.codes_get_long(gid,k)
        expected=FIELDS[field];step=.01 if grid=="001" else .025
        if (n("edition"),g("centre"),n("discipline"),n("parameterCategory"),n("parameterNumber"),n("typeOfFirstFixedSurface"),n("level"),n("dataDate"),n("dataTime"),n("endStep"),g("stepType"),g("gridType"),n("generatingProcessIdentifier"))!=(2,"lfpw",0,expected[1],expected[2],1 if height is None else 103,0 if height is None else height,20261220,1200,lead,"instant","regular_ll",204):raise ValueError("physical metadata")
        if g("units")!=expected[3] or any(abs(g(k)-step)>1e-8 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees")):raise ValueError("units or resolution")
        if n("bitmapPresent")!=0:raise ValueError("unexpected bitmap")
        lat=list(e.codes_get_array(gid,"latitudes"));lon=list(e.codes_get_array(gid,"longitudes"));v=list(e.codes_get_values(gid))
        if len(lat)!=len(lon) or len(lat)!=len(v) or not v or not all(math.isfinite(x) for x in v):raise ValueError("data")
        coords=[(round(float(y),6),round((float(x)+180)%360-180,6)) for y,x in zip(lat,lon)]
        if len(set(coords))!=len(coords) or not all(42.25-1e-7<=y<=42.5+1e-7 and 1.65-1e-7<=x<=1.95+1e-7 for y,x in coords):raise ValueError("subset geometry")
        packing=2.**n("binaryScaleFactor")*10.**(-n("decimalScaleFactor"))
        return {"coords":coords,"values":[float(x) for x in v],"packing_step":packing}
    finally:e.codes_release(gid)

def replay():
    import eccodes as e
    z,d=pinned(17443414391);fields={}
    with z:
        if d["cycle"]!=CYCLE or d["captured"]!=8 or len(d["rows"])!=8:raise ValueError("WCS roster")
        for r in d["rows"]:
            key=(r["grid"],r["field"]);height=None if key[1]=="terrain" else 2
            if key in fields or r["url"]!=coverage_url(*key,height):raise ValueError("request identity")
            fields[key]=decode(z.read(r["file"]),*key,height)
    s,sr=pinned(17444380129)
    with s:
        if len(sr["fields"])!=2:raise ValueError("SP3 roster")
        matches=[f for f in sr["fields"] if (f["metadata"].get("discipline"),f["metadata"].get("parameterCategory"),f["metadata"].get("parameterNumber"))==(0,3,6)]
        if len(matches)!=1:raise ValueError("SP3 terrain roster")
        raw=s.read(matches[0]["filename"])
    gid=e.codes_new_from_message(raw)
    try:
        if (e.codes_get_long(gid,"typeOfFirstFixedSurface"),e.codes_get_long(gid,"dataDate"),e.codes_get_long(gid,"dataTime"),e.codes_get_long(gid,"endStep"),e.codes_get_long(gid,"generatingProcessIdentifier"))!=(1,20261220,1200,0,204):raise ValueError("SP3 physical metadata")
        _,coarse=read_sp2();stations=[];summaries=[]
        for grid in ("001","0025"):
            t,tw,rh,terrain=[fields[grid,f] for f in FIELDS]
            coords=t["coords"]
            if any(x["coords"]!=coords for x in (tw,rh,terrain)):raise ValueError("same-grid support")
            q=[qc(a,b,c,t["packing_step"],tw["packing_step"],rh["packing_step"]) for a,b,c in zip(t["values"],tw["values"],rh["values"])]
            summaries.append({"grid":grid,"cells":len(q),"rh_above_100":sum(v>100 for v in rh["values"]),"tw_above_t":sum(b>a for a,b in zip(t["values"],tw["values"])),"suspect":sum(x["state"]!="VALID" for x in q),"corrected_rh":sum("RH_QUANTIZATION_CLIP" in x.get("flags",[]) for x in q)})
            for sid,st in sorted(STATIONS.items()):
                i=min(range(len(coords)),key=lambda i:(coords[i][0]-st["lat"])**2+((coords[i][1]-st["lon"])*math.cos(math.radians(st["lat"])))**2)
                cell=coords[i];h=terrain["values"][i]
                if grid=="001":
                    pt=e.codes_grib_find_nearest(gid,*cell)[0]
                    if (round(float(pt["lat"]),6),round((float(pt["lon"])+180)%360-180,6))!=cell:raise ValueError("SP3 cell")
                    native=float(pt["value"])
                else:
                    p=[v for k,v in coarse.items() if k[0]==sid and tuple(v["cell"])==cell]
                    if len(p)!=1:raise ValueError("SP2 cell")
                    native=p[0]["height_m"]
                stations.append({"grid":grid,"station":sid,"cell":cell,"terrain_wcs_m":h,"terrain_package_m":native,"terrain_delta_m":h-native,"station_elevation_m":st["elevation_m"],"t_c":t["values"][i]-273.15,"tw_c":tw["values"][i]-273.15,"rh":rh["values"][i],"qc":q[i]})
    finally:e.codes_release(gid)
    return {"schema":"arome-wcs-qc-reconciliation/1","cycle":CYCLE,"summaries":summaries,"stations":stations,"calibrated":False,"z2_verified":False,"scientific_skill_verified":False,"note":"Raw inputs remain immutable; RH adjustment only within half packing interval plus numerical slack; Tw inconsistency outside bound is suspect, not clamped. Terrain parity differences recorded without claiming equality."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    d=replay();a.out.mkdir(parents=True,exist_ok=False)
    raw=json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n";(a.out/"receipt.json").write_text(raw)
    print(json.dumps({"summaries":d["summaries"],"stations":d["stations"],"receipt_sha256":sha256(raw.encode()).hexdigest()}))
