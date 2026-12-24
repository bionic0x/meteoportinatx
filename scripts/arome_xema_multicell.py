"""Bounded retrospective multicell experiment. No observations used for selection."""
import argparse
from datetime import timedelta
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import tempfile
import zipfile

from arome_xema_native_m2 import STATIONS, INIT, LEVELS, EXPECTED, bracket, valid
from arome_thermal_preserve import PINS, verify
from alp_radiation_preserve import download_original

RADIUS_M=7000
MAX_TERRAIN_DELTA_M=300
STEP=.025


def distance(a,b):
    lat1,lon1,lat2,lon2=map(math.radians,(*a,*b))
    h=math.sin((lat2-lat1)/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371000*2*math.asin(min(1,math.sqrt(h)))


def targets():
    return {(sid,i,j):(s["lat"]+STEP*i,s["lon"]+STEP*j)
            for sid,s in STATIONS.items() for i in range(-2,3) for j in range(-2,3)}


def select_station(sid, rows, geometry):
    """Fixed terrain/distance rank, never select on forecast errors or M2 temperatures."""
    s=STATIONS[sid]
    loc=(s["lat"],s["lon"])
    z=s["elevation_m"]
    candidates=[]
    for name in sorted(k for k in targets() if k[0]==sid):
        seq=[rows[name,h] for h in range(7)]
        cell=seq[0]["cell"]
        if any(r["cell"]!=cell for r in seq):raise ValueError("changing native cell")
        dist=distance(loc,cell)
        g=geometry.get(name)
        if g is not None and g["cell"]!=cell:raise ValueError("terrain grid mismatch")
        terrain=g["height_m"] if g else None
        delta=abs(terrain-z) if valid(terrain) else None
        eligible=dist<=RADIUS_M and delta is not None and delta<=MAX_TERRAIN_DELTA_M
        records=[]
        for lead,row in enumerate(seq):
            raw=row.get("t2m")
            m0=raw-273.15 if valid(raw) and 180<raw<330 else None
            m1=m0-.0065*(z-terrain) if m0 is not None and valid(terrain) else None
            if terrain is None:
                m2={"state":"UNKNOWN","reason":"NATIVE_TERRAIN_UNVERIFIED","temperature_c":None}
            elif z+2<terrain:
                m2={"state":"UNKNOWN","reason":"BELOW_NATIVE_TERRAIN","temperature_c":None}
            else:
                m2=bracket(row,z+2)
            records.append({"lead_h":lead,"valid_utc":(INIT+timedelta(hours=lead)).isoformat(),
                            "m0_c":m0,"m1_c":m1,"m2":m2})
        candidates.append({"offset":list(name[1:]),"cell":list(cell),"distance_m":dist,
                           "terrain_m":terrain,"terrain_delta_m":delta,"terrain_source":g,
                           "eligible":eligible,"records":records,
                           "supported":sum(r["m2"]["state"]=="EXPERIMENTAL" for r in records)})
    if len({tuple(c["cell"]) for c in candidates})!=25:raise ValueError("duplicate grid cells")
    nearest=next(c for c in candidates if c["offset"]==[0,0])
    eligible=[c for c in candidates if c["eligible"]]
    selected=min(eligible,key=lambda c:(c["terrain_delta_m"],c["distance_m"],c["offset"])) if eligible else None
    return {"station":sid,"target":s,"candidates":candidates,"nearest_offset":[0,0],
            "nearest_supported":nearest["supported"],"eligible_cells":len(eligible),
            "selected_offset":selected["offset"] if selected else None,
            "selected_supported":selected["supported"] if selected else 0,
            "any_eligible_support_by_hour":[any(c["records"][h]["m2"]["state"]=="EXPERIMENTAL" for c in eligible) for h in range(7)],
            "selection":"fixed terrain absolute difference, then horizontal distance; no skill or support optimization"}


def decode(path,package,rows,geometry,points):
    import eccodes as e
    inventory={};selected=0;static_count=0;grid_cache={}
    with path.open("rb") as f:
        while True:
            start=f.tell()
            gid=e.codes_grib_new_from_file(f)
            if gid is None:break
            try:
                short=e.codes_get(gid,"shortName")
                leveltype=e.codes_get(gid,"typeOfLevel")
                level=e.codes_get(gid,"level")
                ident=(short,leveltype,level)
                inventory[str(ident)]=inventory.get(str(ident),0)+1
                if package=="IP1":
                    if short not in ("t","z") or leveltype!="isobaricInhPa" or level not in LEVELS:continue
                    key=short;pressure=level
                elif package=="SP2" and short in ("h","orog","gh") and leveltype=="surface" and level==0:
                    key="terrain";pressure=None
                elif short in ("sp","pres") and leveltype=="surface" and level==0:
                    key="sp";pressure=None
                elif short in ("2t","t2m","t") and leveltype=="heightAboveGround" and level==2:
                    key="t2m";pressure=None
                else:continue
                if e.codes_get(gid,"stepType")!="instant":continue
                lead=e.codes_get(gid,"endStep")
                if type(lead) is not int or not 0<=lead<=6:raise ValueError("lead mismatch")
                if key=="terrain" and lead!=0:raise ValueError("unexpected terrain time")
                valid_at=INIT+timedelta(hours=lead)
                if (e.codes_get(gid,"centre")!="lfpw" or e.codes_get(gid,"dataDate")!=20261220 or
                        e.codes_get(gid,"dataTime")!=600 or e.codes_get(gid,"validityDate")!=int(valid_at.strftime("%Y%m%d")) or
                        e.codes_get(gid,"validityTime")!=int(valid_at.strftime("%H%M")) or
                        e.codes_get(gid,"stepUnits")!=1 or e.codes_get(gid,"gridType")!="regular_ll" or
                        any(abs(e.codes_get(gid,k)-.025)>1e-8 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees"))):
                    raise ValueError("native metadata mismatch")
                unit=e.codes_get(gid,"units").replace(" ","")
                if unit not in ({"t":{"K"},"t2m":{"K"},"z":{"m**2s**-2","m2s-2","m^2s^-2"},"sp":{"Pa"},"terrain":{"m","gpm"}}[key]):
                    raise ValueError("unit mismatch")
                field_sha=sha256(e.codes_get_message(gid)).hexdigest()
                if key=="terrain":
                    name_native=e.codes_get(gid,"name")
                    if not any(w in name_native.lower() for w in ("height","orography","altitude")):
                        raise ValueError("unverified terrain field semantics")
                    static_count+=1
                else:
                    selected+=1
                grid=e.codes_get(gid,"md5GridSection")
                if grid not in grid_cache:
                    locations=[]
                    for name,(lat,lon) in points.items():
                        pt=e.codes_grib_find_nearest(gid,lat,lon)[0]
                        cell=(round(float(pt["lat"]),6),round((float(pt["lon"])+180)%360-180,6))
                        if abs(cell[0]-lat)>.012501 or abs(cell[1]-lon)>.012501:
                            raise ValueError("unexpected native cell")
                        locations.append((name,cell,int(pt["index"])))
                    grid_cache[grid]=locations
                locations=grid_cache[grid]
                values=e.codes_get_elements(gid,"values",[x[2] for x in locations])
                if len(values)!=len(locations):raise ValueError("incomplete nearest values")
                for (name,cell,_),value in zip(locations,values):
                    v=float(value)
                    if not valid(v) or abs(v)>=1e8:raise ValueError("invalid native value")
                    if key=="terrain":
                        if not -500<v<9000 or name in geometry:raise ValueError("invalid duplicate terrain")
                        geometry[name]={"cell":cell,"height_m":v,"short_name":short,
                                        "name":name_native,"units":unit,"field_sha256":field_sha}
                        continue
                    row=rows.setdefault((name,lead),{"cell":cell,"levels":{},"sources":[]})
                    if row["cell"]!=cell:raise ValueError("profile cells differ")
                    dst=row if pressure is None else row["levels"].setdefault(pressure,{})
                    if key in dst:raise ValueError("duplicate native field")
                    dst[key]=v
                    row["sources"].append({"field":key,"pressure_hpa":pressure,"field_sha256":field_sha,"offset":start})
            finally:e.codes_release(gid)
    return {"selected_fields":selected,"terrain_fields":static_count,"inventory":inventory}


def replay(out,download=download_original):
    rows,geometry,packages={}, {}, {}
    points=targets()
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        for aid,pin in PINS.items():
            raw=download(aid)
            verified=verify(raw,pin)
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                for name,identity in verified.items():
                    package=name.split(".")[0]
                    path=folder/name
                    with archive.open(name) as source,path.open("xb") as target:
                        while block:=source.read(1024**2):target.write(block)
                    result=decode(path,package,rows,geometry,points)
                    if result["selected_fields"]!=EXPECTED[package]:
                        raise ValueError("unexpected thermal field count")
                    packages[package]={**identity,"artifact_id":aid,"zip_sha256":pin["sha"],
                                       "selected_fields":result["selected_fields"],
                                       "terrain_fields":result["terrain_fields"]}
                    path.unlink()
            del raw
    if set(packages)!=set(EXPECTED) or set(rows)!={(p,h) for p in points for h in range(7)}:
        raise ValueError("incomplete native inventory")
    if geometry and set(geometry)!=set(points):raise ValueError("incomplete terrain inventory")
    stations=[select_station(sid,rows,geometry) for sid in STATIONS]
    report={"schema":"arome-xema-multicell/1","cycle":INIT.isoformat(),"grid_degrees":STEP,
            "radius_m":RADIUS_M,"max_terrain_delta_m":MAX_TERRAIN_DELTA_M,"max_gap_m":1500,
            "packages":packages,"terrain_verified":bool(geometry),"candidate_profiles":len(rows),
            "stations":stations,"expected_station_hours":28,
            "nearest_supported":sum(s["nearest_supported"] for s in stations),
            "selected_supported":sum(s["selected_supported"] for s in stations),
            "upper_bound_supported":sum(sum(s["any_eligible_support_by_hour"]) for s in stations),
            "matched_observations":0,"calibrated":False,"retrospective":True,"ledger_eligible":False,
            "wet_bulb_c":None,"note":"Experimental fixed rank; 7km and 300m design bounds, not calibrated; hourly upper bound diagnostic, not operational switching. No extrapolation."}
    raw=json.dumps(report,sort_keys=True,allow_nan=False,indent=2)+"\n"
    (out/"receipt.json").write_text(raw,encoding="utf-8")
    print(json.dumps({k:report[k] for k in ("terrain_verified","candidate_profiles","nearest_supported",
                                          "selected_supported","upper_bound_supported","calibrated")} | {"receipt_sha256":sha256(raw.encode()).hexdigest()}))
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    replay(p.parse_args().out)
