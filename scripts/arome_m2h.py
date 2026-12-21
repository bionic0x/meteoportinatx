"""Retrospective height-coordinate experiment, independent of pressure-only M2."""
import argparse
from datetime import datetime, timedelta
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen
from urllib.parse import urlparse
import zipfile

from arome_hp2_vertical_witness import read_sp2, G0
from arome_contemporary_orography import CYCLE, URL
from arome_xema_native_m2 import STATIONS, valid
from arome_xema_multicell import distance
from alp_radiation_preserve import download_original

HP2_ARTIFACT=17427304144
HP2_SHA="49357dc4bc205e33502e3a8881c9de23a1402057bc1e4edf424915c53979ee5b"
HP2_RECEIPT_SHA="1ec3bbe20918cf47287f59dd7c1dc90911fb765224f3183a2e8269713ed0d96f"
LEVELS=(10,20,35,50,75,100,150,200,250,375,500)
LIMITS={"SP1":300*1024**2,"HP1":1800*1024**2}
MAX_GAP=150
TOLERANCE=1.0


def fetch(package,path):
    url=URL.replace("SP2",package)
    digest=sha256();n=0
    with urlopen(Request(url,headers={"User-Agent":"MeteoPortinatx bounded M2-H audit/1"}),timeout=120) as response:
        final=response.geturl()
        if urlparse(final).scheme!="https" or urlparse(final).hostname!=urlparse(url).hostname:
            raise ValueError("unexpected redirect")
        declared=response.headers.get("Content-Length")
        if declared and int(declared)>LIMITS[package]:raise ValueError("package exceeds fixed budget")
        with path.open("xb") as out:
            while block:=response.read(1024**2):
                n+=len(block)
                if n>LIMITS[package]:raise ValueError("byte limit")
                digest.update(block);out.write(block)
        info={"etag":response.headers.get("ETag"),"last_modified":response.headers.get("Last-Modified")}
    if not n or (declared and n!=int(declared)):raise ValueError("incomplete package")
    return {"url":url,"resolved_url":final,"bytes":n,"sha256":digest.hexdigest(),**info}


def read_hp2(points,sp2,download=download_original):
    raw=download(HP2_ARTIFACT)
    if len(raw)!=1826257 or sha256(raw).hexdigest()!=HP2_SHA:raise ValueError("HP2 ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None:raise ValueError("HP2 CRC")
        receipt=z.read("receipt.json")
    if sha256(receipt).hexdigest()!=HP2_RECEIPT_SHA:raise ValueError("HP2 receipt")
    d=json.loads(receipt)
    if d["cycle"]!=CYCLE or d["sp2_field_sha256"]!=sp2["field_sha256"] or set(d["fields"])!={"20","50","100"}:
        raise ValueError("HP2 source mismatch")
    refs={k:{} for k in points}
    for h,f in d["fields"].items():
        if len(f["values"])!=100:raise ValueError("HP2 cell count")
        for v in f["values"]:
            k=tuple(v["key"])
            if tuple(v["cell"])!=tuple(points[k]["cell"]) or v["sp2_m"]!=points[k]["height_m"]:
                raise ValueError("HP2/SP2 point mismatch")
            refs[k][int(h)]=v["geopotential_height_m"]-int(h)
    for k,levels in refs.items():
        if set(levels)!={20,50,100} or max(levels.values())-min(levels.values())>TOLERANCE:
            raise ValueError("inconsistent HP2 nominal reference")
    return refs


def fixed_surface_code(e, gid):
    """Read the GRIB2 code as a long, not the ecCodes concept string."""
    return e.codes_get_long(gid, "typeOfFirstFixedSurface")


def decode(path,package,sp2,points,out,rows):
    import eccodes as e
    inventory={};fields=[];seen=set();locations=None
    with path.open("rb") as stream:
        while True:
            start=stream.tell()
            gid=e.codes_grib_new_from_file(stream)
            if gid is None:break
            try:
                key=tuple(e.codes_get(gid,k) for k in ("discipline","parameterCategory","parameterNumber","typeOfLevel"))
                inventory[str(key)]=inventory.get(str(key),0)+1
                if key not in ((0,0,0,"heightAboveGround"),(0,3,4,"heightAboveGround")):continue
                h=e.codes_get(gid,"level");lead=e.codes_get(gid,"endStep")
                if not 0<=lead<=6:continue
                if package=="SP1" and h!=2:continue
                if package=="HP1" and (h not in LEVELS or key[:3]!=(0,0,0)):continue
                typ="t" if key[:3]==(0,0,0) else "z"
                ident=(typ,h,lead)
                if ident in seen:raise ValueError("duplicate field")
                seen.add(ident)
                m={k:e.codes_get(gid,k) for k in ("centre","dataDate","dataTime","validityDate","validityTime","stepType",
                      "stepUnits","gridType","generatingProcessIdentifier","units","typeOfFirstFixedSurface")}
                m["typeOfFirstFixedSurface_label"]=m["typeOfFirstFixedSurface"]
                m["typeOfFirstFixedSurface"]=fixed_surface_code(e,gid)
                when=datetime.fromisoformat(CYCLE.replace("Z","+00:00"))+timedelta(hours=lead)
                if (m["centre"]!="lfpw" or m["dataDate"]!=20261220 or m["dataTime"]!=1200
                        or m["validityDate"]!=int(when.strftime("%Y%m%d")) or m["validityTime"]!=int(when.strftime("%H%M"))
                        or m["stepType"]!="instant" or m["stepUnits"]!=1 or m["gridType"]!="regular_ll"
                        or m["generatingProcessIdentifier"]!=sp2["metadata"]["generatingProcessIdentifier"]
                        or e.codes_get(gid,"md5GridSection")!=sp2["grid_sha"] or m["typeOfFirstFixedSurface"]!=103):
                    raise ValueError("thermal metadata mismatch")
                if typ=="t" and m["units"]!="K":raise ValueError("temperature units")
                if typ=="z" and m["units"].replace(" ","") not in ("m**2s**-2","m2s-2","m^2s^-2"):raise ValueError("geopotential units")
                if locations is None:
                    locations=[]
                    for k,ref in sorted(points.items()):
                        pt=e.codes_grib_find_nearest(gid,*ref["cell"])[0]
                        cell=(round(float(pt["lat"]),6),round((float(pt["lon"])+180)%360-180,6))
                        if tuple(ref["cell"])!=cell:raise ValueError("thermal native cell mismatch")
                        locations.append((k,int(pt["index"])))
                vals=e.codes_get_elements(gid,"values",[x[1] for x in locations])
                if len(vals)!=len(locations):raise ValueError("missing cells")
                raw=e.codes_get_message(gid)
                filename=f"{package}-{typ}-{h}m-{lead}h.grib2"
                (out/filename).write_bytes(raw)
                fields.append({"type":typ,"height_m":h,"lead":lead,"offset":start,"bytes":len(raw),
                               "sha256":sha256(raw).hexdigest(),"filename":filename,"metadata":m})
                for (k,_),v in zip(locations,vals):
                    v=float(v)
                    if not valid(v) or (typ=="t" and not 180<v<330) or (typ=="z" and not -500<v/G0<12000):
                        raise ValueError("thermal QC")
                    row=rows.setdefault((k,lead),{})
                    if (typ,h) in row:raise ValueError("duplicate sampled value")
                    row[typ,h]=v
            finally:e.codes_release(gid)
    return fields,inventory


def interpolate(profile,target,reference):
    """Fixed adjacent levels only. No extrapolation or missing-level bridging."""
    unknown={"state":"UNKNOWN","temperature_c":None}
    if not valid(reference) or not valid(target):return {**unknown,"reason":"NO_REFERENCE"}
    agl=target-reference
    if agl<LEVELS[0] or agl>LEVELS[-1]:return {**unknown,"reason":"OUTSIDE_HEIGHT_SUPPORT"}
    for h in LEVELS:
        if abs(agl-h)<1e-8:
            t=profile.get(h)
            if not valid(t) or not 180<t<330:return {**unknown,"reason":"MISSING_LEVEL"}
            return {"state":"EXPERIMENTAL_CONDITIONAL","temperature_c":t-273.15,"levels_m":[h,h],"agl_m":agl}
    for a,b in zip(LEVELS,LEVELS[1:]):
        if a<agl<b:
            ta,tb=profile.get(a),profile.get(b)
            if b-a>MAX_GAP or not all(valid(x) and 180<x<330 for x in (ta,tb)):
                return {**unknown,"reason":"MISSING_OR_WIDE_BRACKET"}
            return {"state":"EXPERIMENTAL_CONDITIONAL","temperature_c":ta+(tb-ta)*(agl-a)/(b-a)-273.15,
                    "levels_m":[a,b],"agl_m":agl,"gap_m":b-a,"gradient_c_km":1000*(tb-ta)/(b-a)}
    raise AssertionError("unreachable")


def select(sid,points,refs):
    s=STATIONS[sid];z=s["elevation_m"];loc=(s["lat"],s["lon"])
    eligible=[]
    for k,p in points.items():
        if k[0]!=sid:continue
        ref=refs[k][20];delta=z-ref;d=distance(loc,p["cell"])
        if 8<=delta<=300 and d<=7000:eligible.append((delta,d,k))
    return min(eligible)[2] if eligible else None


def replay(out):
    sp2,points=read_sp2()
    refs=read_hp2(points,sp2)
    rows={};packages={}
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        for package in ("SP1","HP1"):
            path=Path(tmp)/f"{package}.grib2"
            source=fetch(package,path)
            if package=="SP1" and source["sha256"]!="c40eb22c8e63c1eac1c4e737a9bbd67cab3c20d5eac758abdbdc8836bc6c33aa":
                raise ValueError("SP1 original source digest changed")
            fields,inventory=decode(path,package,sp2,points,out,rows)
            packages[package]={"source":source,"fields":fields,"inventory":inventory,
                               "full_package_archived":False}
            path.unlink()
    records=[]
    z2_checks=[]
    for k in sorted(points):
        for lead in range(7):
            row=rows.get((k,lead),{})
            if ("z",2) in row and ("t",2) in row:
                nominal=row["z",2]/G0-2
                z2_checks.append({"key":list(k),"lead":lead,"nominal_reference_m":nominal,
                                  "hp2_delta_m":nominal-refs[k][20],"sp2_delta_m":nominal-points[k]["height_m"]})
    for sid,s in STATIONS.items():
        selected=select(sid,points,refs)
        for lead in range(7):
            near=rows.get(((sid,0,0),lead),{})
            row=rows.get((selected,lead),{}) if selected else {}
            profile={h:row.get(("t",h)) for h in LEVELS}
            m=interpolate(profile,s["elevation_m"]+2,refs[selected][20] if selected else None)
            h2=all(h in (20,50,100) for h in m.get("levels_m",[0]))
            record={"station":sid,"lead":lead,"selected":list(selected) if selected else None,
                    "cell":points[selected]["cell"] if selected else None,"profile_k":profile,
                    "m0_nearest_c":near["t",2]-273.15 if ("t",2) in near else None,
                    "m0_selected_c":row["t",2]-273.15 if ("t",2) in row else None,
                    "m1_c":None,"m2h":m,"exact_hp2_witness_for_bracket":lead==0 and h2,
                    "m2s_c":None,"wet_bulb_c":None}
            records.append(record)
    result={"schema":"arome-m2h/1","cycle":CYCLE,"packages":packages,"records":records,
            "z2_checks":z2_checks,"z2_hp2_within_1m":sum(abs(x["hp2_delta_m"])<=TOLERANCE for x in z2_checks),
            "z2_sp2_within_1m":sum(abs(x["sp2_delta_m"])<=TOLERANCE for x in z2_checks),
            "expected_z2":700,"expected":28,"conditional_supported":sum(x["m2h"]["state"]=="EXPERIMENTAL_CONDITIONAL" for x in records),
            "hp2_bracket_witness":sum(x["m2h"]["state"]=="EXPERIMENTAL_CONDITIONAL" and x["exact_hp2_witness_for_bracket"] for x in records),
            "calibrated":False,"m2s_enabled":False,"ledger_eligible":False,"matched_observations":0,
            "note":"Nominal reference from lead-0 HP2; other heights/times conditional. SP1 T2m only baseline, never used in M2-H interpolation. Z2 witness only if present in SP1. Fixed selection before inspecting temperatures; 7km/300m bounds and 10–500m levels, no extrapolation."}
    raw=json.dumps(result,sort_keys=True,allow_nan=False,indent=2)+"\n"
    (out/"receipt.json").write_text(raw,encoding="utf-8")
    print(json.dumps({k:result[k] for k in ("expected","conditional_supported","hp2_bracket_witness","expected_z2","z2_hp2_within_1m","z2_sp2_within_1m","calibrated")} | {"z2_count":len(z2_checks),"receipt_sha256":sha256(raw.encode()).hexdigest()}))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    replay(p.parse_args().out)
