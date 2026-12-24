"""Strict WCS to ALP/GEO-05 native grid adapter; no gun-level forecast."""
import argparse
from dataclasses import replace
from datetime import datetime,timedelta
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from urllib.parse import urlencode
import zipfile

from alp_radiation_preserve import download_original
from alp_resource_constraints import Reservoir,Circuit,Request,dispatch
from arome_wcs_qc_reconcile import BASE,FIELDS,qc

CYCLE="2026-12-20T12:00:00Z"
CYCLES=("2026-12-18T06:00:00Z","2026-12-19T12:00:00Z",CYCLE)
TRANS=(17448995277,21886,"456075895fab8c69477eaba4c13c2e945152d73abeffc743ef50e342adb185b4","3d372690c00bf388035cf836f57d56dbb54a6d2929cfb489dead8be71976b0c2")
CANDIDATES=(17322475671,114307,"ca74f9a1602874c46d0d4c6b46d38906ed453e930319db7b268b39107595466e")
BBOX=(1.55,42.4,2.25,42.7)
KINDS={**FIELDS,"wind":("WIND_SPEED__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND",2,1,"m s**-1")}
THRESHOLDS=(-2.,-4.)
WIND_LIMITS=(6.,10.)

def number(x):
    return type(x) in (float,int) and math.isfinite(x)

def url(grid,field,height,lead,cycle):
    if grid not in ("001","0025") or field not in KINDS or cycle not in CYCLES or type(lead)!=int or not 0<=lead<=6:raise ValueError("roster")
    if height!=(None if field=="terrain" else 10 if field=="wind" else 2):raise ValueError("height")
    params=[("service","WCS"),("version","2.0.1"),("coverageid",KINDS[field][0]+"___"+cycle.replace(":",".")),("subset",f"time({lead*3600})")]
    if height is not None:params.append(("subset",f"height({height})"))
    params.extend([("subset","lat(42.40,42.70)"),("subset","long(1.55,2.25)"),("format","application/wmo-grib")])
    return BASE+"MF-NWP-HIGHRES-AROME-"+grid+"-FRANCE-WCS/GetCoverage?"+urlencode(params)

def decode(raw,grid,field,height,lead,cycle):
    import eccodes as e
    gid=e.codes_new_from_message(raw)
    try:
        g=lambda k:e.codes_get(gid,k)
        n=lambda k:e.codes_get_long(gid,k)
        t=datetime.fromisoformat(cycle);v=t+timedelta(hours=lead);k=KINDS[field]
        expected=(2,"lfpw",0,k[1],k[2],1 if height is None else 103,0 if height is None else height,int(t.strftime("%Y%m%d")),int(t.strftime("%H%M")),lead,int(v.strftime("%Y%m%d")),int(v.strftime("%H%M")),"instant","regular_ll",204,k[3],0)
        actual=(n("edition"),g("centre"),n("discipline"),n("parameterCategory"),n("parameterNumber"),n("typeOfFirstFixedSurface"),n("level"),n("dataDate"),n("dataTime"),n("endStep"),n("validityDate"),n("validityTime"),g("stepType"),g("gridType"),n("generatingProcessIdentifier"),g("units"),n("bitmapPresent"))
        if actual!=expected:raise ValueError("physical metadata "+field)
        step=.01 if grid=="001" else .025
        if any(abs(g(k)-step)>1e-8 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees")):raise ValueError("spacing")
        coords=[(round(float(y),6),round((float(x)+180)%360-180,6)) for y,x in zip(e.codes_get_array(gid,"latitudes"),e.codes_get_array(gid,"longitudes"))]
        values=[float(x) for x in e.codes_get_values(gid)]
        if len(coords)!=len(values) or len(set(coords))!=len(coords) or not values or not all(math.isfinite(x) for x in values):raise ValueError("invalid cells")
        if not all(BBOX[1]-1e-7<=y<=BBOX[3]+1e-7 and BBOX[0]-1e-7<=x<=BBOX[2]+1e-7 for y,x in coords):raise ValueError("bbox")
        if field=="wind" and not all(0<=x<=120 for x in values):raise ValueError("wind QC")
        if field=="terrain" and not all(-500<x<9000 for x in values):raise ValueError("terrain QC")
        return {"coords":coords,"values":values,"step":2.**n("binaryScaleFactor")*10.**(-n("decimalScaleFactor"))}
    finally:e.codes_release(gid)

def candidates():
    aid,n,h=CANDIDATES;raw=download_original(aid)
    if len(raw)!=n or sha256(raw).hexdigest()!=h:raise ValueError("candidate ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or z.namelist()!=["pilot-forcing.json"]:raise ValueError("candidate ZIP")
        d=json.loads(z.read("pilot-forcing.json"))
    if d["schema"]!="geo05-grandvalira-strata-forcing/1" or d["operational"] is not False or d["sector_assignment"] is not None or len(d["selected_candidates"])!=28:raise ValueError("candidate contract")
    rows=d["selected_candidates"]
    for k,r in rows.items():
        if r["osm_id"]!=k or r["kind"]!="cannon" or not all(number(r[x]) for x in ("lat","lon","z_m")) or not (BBOX[1]<=r["lat"]<=BBOX[3] and BBOX[0]<=r["lon"]<=BBOX[2]):raise ValueError("candidate coordinates")
    return rows

def distance(a,b):
    p,q=map(math.radians,(a[0],b[0]));d=q-p;l=math.radians(b[1]-a[1])
    h=math.sin(d/2)**2+math.cos(p)*math.cos(q)*math.sin(l/2)**2
    return 6371008.8*2*math.asin(math.sqrt(max(0,min(1,h))))

def screen_pair(a,b,threshold,max_wind):
    if threshold not in THRESHOLDS or max_wind not in WIND_LIMITS:raise ValueError("scenario")
    if (a["grid"],a["cell"],a["candidate"],a["cycle"])!=(b["grid"],b["cell"],b["candidate"],b["cycle"]) or b["lead_h"]!=a["lead_h"]+1:raise ValueError("different support")
    if not all(r["qc"]["state"]=="VALID" and number(r["qc"]["tw_qc_k"]) and number(r["wind_ms"]) and 0<=r["wind_ms"]<=120 for r in (a,b)):return "UNKNOWN"
    warm=max(r["qc"]["tw_qc_k"]-273.15 for r in (a,b))>threshold
    windy=max(r["wind_ms"] for r in (a,b))>max_wind
    return "WARM_AND_WIND" if warm and windy else "WARM" if warm else "WIND" if windy else "SAMPLED_ELIGIBLE"

def scenario(rows,threshold,max_wind):
    """Same H10.3 synthetic fixture, independent one-machine scenarios."""
    r=Reservoir(100.,120.,10.,2.,12.);c=Circuit("C",12.,100.,.75,100.);q=Request("A","C",10.,2.,5.,.7,0)
    out=[]
    for a,b in zip(rows,rows[1:]):
        state=screen_pair(a,b,threshold,max_wind);admit=q if state=="SAMPLED_ELIGIBLE" else replace(q,max_flow_m3h=0.,min_flow_m3h=0.)
        d=dispatch(r,[c],[admit],100.);r=replace(r,storage_m3=d["storage_end_m3"]);x=d["allocations"][0]
        if state!="SAMPLED_ELIGIBLE" and x["water_m3"]!=0:raise ArithmeticError("gate bypass")
        out.append({"start_h":a["lead_h"],"end_h":b["lead_h"],"state":state,"water_m3":x["water_m3"],"energy_kwh":x["energy_kwh"],"retained_kg":x["retained_kg"],"loss_kg":x["loss_kg"],"refill_m3":d["refill_m3"],"spill_m3":d["spill_m3"],"storage_end_m3":r.storage_m3})
    totals={k:sum(x[k] for x in out) for k in ("water_m3","energy_kwh","retained_kg","loss_kg","refill_m3","spill_m3")}
    if abs(100+totals["refill_m3"]-totals["spill_m3"]-totals["water_m3"]-r.storage_m3)>1e-8 or abs(totals["water_m3"]*1000-totals["retained_kg"]-totals["loss_kg"])>1e-6:raise ArithmeticError("closure")
    return {"threshold_c":threshold,"wind_limit_ms":max_wind,"hours":out,"totals":totals,"operational":False}

def capture(pin,base=False):
    # frozen() expects one cycle; additional archive is independently pinned here.
    aid,n,h,rh=pin;raw=download_original(aid)
    if len(raw)!=n or sha256(raw).hexdigest()!=h:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("CRC")
        b=z.read("receipt.json")
        if sha256(b).hexdigest()!=rh:raise ValueError("receipt identity")
        d=json.loads(b);fields={}
        if d["bbox_lonlat"]!=list(BBOX) or d["captured"]!=len(d["rows"]):raise ValueError("capture contract")
        for r in d["rows"]:
            g,f,c,l=r["grid"],r["field"],r.get("cycle",CYCLE),r.get("lead_h",0);height=None if f=="terrain" else 10 if f=="wind" else 2
            k=(g,f,c,l)
            if k in fields or r["url"]!=url(g,f,height,l,c) or r["state"]!="GRIB_CAPTURED":raise ValueError("request")
            raw=z.read(r["file"])
            if len(raw)!=r["bytes"] or sha256(raw).hexdigest()!=r["sha256"]:raise ValueError("message identity")
            fields[k]=decode(raw,g,f,height,l,c)
        if base:
            expected={(g,f,CYCLE,0) for g in ("001","0025") for f in FIELDS}
        else:
            expected={("001",f,CYCLE,l) for l in range(1,7) for f in ("t2","tw2","rh2")}|{("001","wind",CYCLE,l) for l in range(7)}|{("001",f,c,0) for c in CYCLES[:2] for f in ("t2","tw2","rh2","wind")}
        if set(fields)!=expected:raise ValueError("field roster")
        return fields

def replay(extra=None):
    candidates_roster=candidates()
    f=capture(TRANS,True)
    if extra:
        new=capture(extra)
        if set(f)&set(new):raise ValueError("duplicate")
        f.update(new)
    rows=[];resources=[]
    for g,c,leads in [("001",CYCLE,range(7) if extra else (0,)),("0025",CYCLE,(0,))]+([("001",c,(0,)) for c in CYCLES[:2]] if extra else []):
        terrain=f[g,"terrain",CYCLE,0];coords=terrain["coords"]
        for cid,s in sorted(candidates_roster.items()):
            i=min(range(len(coords)),key=lambda i:distance((s["lat"],s["lon"]),coords[i]));seq=[]
            for l in leads:
                t,tw,rh=[f[g,k,c,l] for k in ("t2","tw2","rh2")]
                wind=f.get((g,"wind",c,l))
                if any(x["coords"]!=coords for x in (t,tw,rh)) or wind is not None and wind["coords"]!=coords:raise ValueError("cell identity")
                a,b,h=[x["values"][i] for x in (t,tw,rh)];q=qc(a,b,h,t["step"],tw["step"],rh["step"])
                # Other cycles use the original terrain grid for locating only; don't claim same-cycle orography.
                height=terrain["values"][i] if c==CYCLE else None
                r={"candidate":cid,"grid":g,"cycle":c,"lead_h":l,"cell":coords[i],"distance_m":distance((s["lat"],s["lon"]),coords[i]),"candidate_z_m":s["z_m"],"native_terrain_m":height,"terrain_delta_m":height-s["z_m"] if height is not None else None,"t_c":a-273.15,"tw_c":b-273.15,"rh_raw":h,"qc":q,"wind_ms":wind["values"][i] if wind else None,"local_gun_forcing_verified":False}
                seq.append(r);rows.append(r)
            if len(seq)==7:
                resources.append({"candidate":cid,"grid":g,"scenarios":[scenario(seq,t,w) for t in THRESHOLDS for w in WIND_LIMITS]})
    return {"schema":"arome-wcs-geo05-native-adapter/1","records":rows,"resource_scenarios":resources,"candidate_count":28,"source_fields":len(f),"operational":False,"calibrated":False,"actual_production":None,"sector_assignment":None,"note":"OSM candidate locations, nearest grid values, no terrain adjustment. Native 10m wind is not gun-height wind. Independent synthetic H10.3 fixture per candidate; do not aggregate volumes or treat as a site network. Two endpoints are not continuous-hour observations. Separate cycles are not proven independent episodes."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--extra",nargs=4)
    a=p.parse_args()
    extra=(int(a.extra[0]),int(a.extra[1]),a.extra[2],a.extra[3]) if a.extra else None
    d=replay(extra);a.out.mkdir(parents=True,exist_ok=False)
    raw=json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n";(a.out/"receipt.json").write_text(raw)
    print(json.dumps({"candidate_count":d["candidate_count"],"records":len(d["records"]),"source_fields":d["source_fields"],"resource_scenarios":len(d["resource_scenarios"]),"receipt_sha256":sha256(raw.encode()).hexdigest()}))
