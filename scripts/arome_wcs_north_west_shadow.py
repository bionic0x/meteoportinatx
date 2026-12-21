"""North-west frozen WCS replay. Strict availability and common cell support."""
import argparse
from datetime import datetime,timedelta
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from urllib.parse import urlencode
import zipfile
from arome_wcs_geo05_native_adapter import KINDS,BASE,CYCLE,distance,qc
from alp_radiation_preserve import download_original

DOMAINS={"haute-ariege":("1.70","42.60","2.12","42.82"),"aran":("0.85","42.60","1.05","42.82"),"benasque":("0.47","42.48","0.69","42.70")}
POINTS={"ax":("haute-ariege",42.7008,1.8139,1400),"ascou":("haute-ariege",42.7289,1.9569,1500),"mijanes":("haute-ariege",42.7279,2.0164,1530),"camurac":("haute-ariege",42.7986,1.9155,1219),"baqueira":("aran",42.6988,.9344,1538),"cerler":("benasque",42.587,.5403,1504)}
PARENT=(17455842842,29110,"5f629be91f24f16e0881a537bef60bb09142fde5c49700a00cf482d4e84837e3","7e9ef1614170a3f6ae63aadb21534a4f8ffddb184b4d62f19d4a3da8ef29c3d2")
RETRY=(17458662296,4599,"209a5a3a81eae80644adba045cc41cbb984d9e01a0cf25b8d769f0deecf747f1","7d79276b4729e1785d8f30af2788165bc7bd8f838baa5c0e7003baeefcbd4303")
ROSTER={(d,g,f) for d in DOMAINS for g in ("001","0025") for f in KINDS}
MISSING={("haute-ariege","001","terrain"),("aran","001","wind"),("aran","0025","t2")}

def request(d,g,f):
    w,s,e,n=DOMAINS[d]
    h=None if f=="terrain" else 10 if f=="wind" else 2
    params=[("service","WCS"),("version","2.0.1"),("coverageid",KINDS[f][0]+"___"+CYCLE.replace(":",".")),("subset","time(0)")]
    if h is not None:params.append(("subset",f"height({h})"))
    params.extend([("subset",f"lat({s},{n})"),("subset",f"long({w},{e})"),("format","application/wmo-grib")])
    return BASE+"MF-NWP-HIGHRES-AROME-"+g+"-FRANCE-WCS/GetCoverage?"+urlencode(params)

def decode(raw,grid,field,height,lead,cycle,bbox):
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
        if not all(bbox[1]-1e-7<=y<=bbox[3]+1e-7 and bbox[0]-1e-7<=x<=bbox[2]+1e-7 for y,x in coords):raise ValueError("bbox")
        if field=="wind" and not all(0<=x<=120 for x in values):raise ValueError("wind QC")
        if field=="terrain" and not all(-500<x<9000 for x in values):raise ValueError("terrain QC")
        return {"coords":coords,"values":values,"step":2.**n("binaryScaleFactor")*10.**(-n("decimalScaleFactor"))}
    finally:e.codes_release(gid)

def capture(pin,roster):
    aid,n,h,rh=pin;raw=download_original(aid)
    if len(raw)!=n or sha256(raw).hexdigest()!=h:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("archive CRC")
        b=z.read("receipt.json")
        if sha256(b).hexdigest()!=rh:raise ValueError("receipt identity")
        r=json.loads(b);out={};seen=set()
        if r["expected"]!=len(roster):raise ValueError("roster size")
        for a in r["rows"]:
            k=(a["domain"],a["grid"],a["field"]);d,g,f=k
            height=None if f=="terrain" else 10 if f=="wind" else 2
            bbox=tuple(map(float,DOMAINS[d]))
            if k not in roster or k in seen or a["cycle"]!=CYCLE or a["lead_h"]!=0 or a["height_m"]!=height or a["bbox_lonlat"]!=list(bbox) or a["url"]!=request(*k):raise ValueError("request identity")
            seen.add(k)
            if a["state"]!="GRIB_CAPTURED":continue
            raw=z.read(a["file"])
            if len(raw)!=a["bytes"] or sha256(raw).hexdigest()!=a["sha256"]:raise ValueError("message identity")
            out[k]=decode(raw,g,f,height,0,CYCLE,bbox)
        if seen!=roster or len(out)!=r["captured"]:raise ValueError("capture roster")
    return out

def replay(final=None):
    f=capture(PARENT,ROSTER);q=capture(RETRY,MISSING)
    if set(f)!=ROSTER-MISSING or set(q)&set(f):raise ValueError("retry roster")
    f.update(q)
    if final:
        add=capture(final,ROSTER-set(f))
        if set(add)&set(f):raise ValueError("duplicate final")
        f.update(add)
    rows=[]
    for site,(d,lat,lon,z) in POINTS.items():
        for g in ("001","0025"):
            fields={k:f.get((d,g,k)) for k in KINDS}
            coords=next(x["coords"] for x in fields.values() if x is not None)
            if any(x["coords"]!=coords for x in fields.values() if x is not None):raise ValueError("geometry")
            i=min(range(len(coords)),key=lambda i:distance((lat,lon),coords[i]))
            v={k:x["values"][i] if x is not None else None for k,x in fields.items()}
            quality=qc(v["t2"],v["tw2"],v["rh2"],*(fields[k]["step"] for k in ("t2","tw2","rh2"))) if all(v[k] is not None for k in ("t2","tw2","rh2")) else {"state":"UNKNOWN","reason":"MISSING_NATIVE_FIELD"}
            states={}
            for t in (-2,-4):
                for w in (6,10):
                    states[f"{t}/{w}"]="UNKNOWN" if quality["state"]!="VALID" or v["wind"] is None else "SAMPLED_ELIGIBLE" if quality["tw_qc_k"]-273.15<=t and v["wind"]<=w else "SAMPLED_INELIGIBLE"
            rows.append({"site":site,"domain":d,"grid":g,"cell":coords[i],"distance_m":distance((lat,lon),coords[i]),"reference_z_m":z,"native_terrain_m":v["terrain"],"t_c":v["t2"]-273.15 if v["t2"] is not None else None,"tw_c":v["tw2"]-273.15 if v["tw2"] is not None else None,"rh":v["rh2"],"wind_ms":v["wind"],"qc":quality,"states":states})
    return {"schema":"north-west-wcs-shadow/1","cycle":CYCLE,"fields":len(f),"missing":sorted(ROSTER-set(f)),"records":rows,"operational":False,"scientific_skill_verified":False,"note":"Single native nearest-cell sample at reference POIs; no local gun height correction or continuous window."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--final",nargs=4);a=p.parse_args()
    final=(int(a.final[0]),int(a.final[1]),*a.final[2:]) if a.final else None
    d=replay(final);a.out.write_text(json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n")
    print(json.dumps({"fields":d["fields"],"missing":d["missing"],"records":d["records"]}))
