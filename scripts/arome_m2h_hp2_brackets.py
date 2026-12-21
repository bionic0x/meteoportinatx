"""Exact HP2 witness for frozen M2-H brackets, no promotion or new thermal fetch."""
import argparse
from datetime import datetime, timedelta
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import zipfile

from arome_m2h import CYCLE, STATIONS, MAX_GAP, TOLERANCE, read_hp2, fixed_surface_code
from arome_hp2_vertical_witness import G0, R, read_sp2, fetch_hp2
from arome_xema_native_m2 import valid
from arome_xema_multicell import distance
from alp_radiation_preserve import download_original

THERMAL_ARTIFACT=17430471654
THERMAL_ZIP_SHA="1e87fd1deabd2b77828e5bc30ab9b545312a19c3ef866e4ca73b9c930db9758b"
THERMAL_RECEIPT_SHA="0aea3044da9147b3463c76342a5793ff97ea050c8df54aeb4f64fd2d9a137dec"
HP2_SOURCE_SHA="563a889abd30391f0426f9addcfe0515f3e0e90ae0ee28b2f33170a6a3ad7d73"
HP2_SOURCE_BYTES=705246357

def thermal_records(download=download_original):
    raw=download(THERMAL_ARTIFACT)
    if len(raw)!=39806710 or sha256(raw).hexdigest()!=THERMAL_ZIP_SHA:
        raise ValueError("thermal ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None: raise ValueError("thermal CRC")
        receipt=z.read("receipt.json")
        if sha256(receipt).hexdigest()!=THERMAL_RECEIPT_SHA: raise ValueError("thermal receipt")
        d=json.loads(receipt)
        if d["cycle"]!=CYCLE or d["schema"]!="arome-m2h/1" or len(d["records"])!=28 or d["calibrated"] is not False:
            raise ValueError("thermal contract")
        fields=[f for p in d["packages"].values() for f in p["fields"]]
        if len(fields)!=84 or len({f["filename"] for f in fields})!=84: raise ValueError("thermal roster")
        for f in fields:
            b=z.read(f["filename"])
            if len(b)!=f["bytes"] or sha256(b).hexdigest()!=f["sha256"]: raise ValueError("thermal field identity")
    return d["records"]

def interpolate_witness(target, a, b, ta, tb):
    unknown={"state":"UNKNOWN","temperature_c":None}
    if not all(valid(x) for x in (target,a,b,ta,tb)) or not (180<ta<330 and 180<tb<330):
        return {**unknown,"reason":"MISSING_OR_INVALID_WITNESS"}
    if a==b and target==a and ta==tb:
        return {"state":"EXPERIMENTAL_WITNESSED","temperature_c":ta-273.15}
    if not 0<b-a<=MAX_GAP or not a<=target<=b:
        return {**unknown,"reason":"OUTSIDE_OR_WIDE_WITNESSED_BRACKET"}
    return {"state":"EXPERIMENTAL_WITNESSED","temperature_c":ta+(tb-ta)*(target-a)/(b-a)-273.15}

def decode(path, sp2, points, needed, out):
    import eccodes as e
    fields={}; samples={}
    with path.open("rb") as stream:
        while True:
            offset=stream.tell()
            gid=e.codes_grib_new_from_file(stream)
            if gid is None:break
            try:
                key=tuple(e.codes_get(gid,k) for k in ("discipline","parameterCategory","parameterNumber","typeOfLevel"))
                if key!=(0,3,4,"heightAboveGround"):continue
                h=e.codes_get(gid,"level"); lead=e.codes_get(gid,"endStep")
                ident=(h,lead)
                if ident not in needed:continue
                if ident in fields:raise ValueError("duplicate HP2 witness")
                when=datetime.fromisoformat(CYCLE.replace("Z","+00:00"))+timedelta(hours=lead)
                m={k:e.codes_get(gid,k) for k in ("centre","dataDate","dataTime","validityDate","validityTime","stepType","stepUnits","gridType","generatingProcessIdentifier","units","md5GridSection")}
                m["surface_code"]=fixed_surface_code(e,gid)
                if (m["centre"]!="lfpw" or m["dataDate"]!=20261220 or m["dataTime"]!=1200
                    or m["validityDate"]!=int(when.strftime("%Y%m%d")) or m["validityTime"]!=int(when.strftime("%H%M"))
                    or m["stepType"]!="instant" or m["stepUnits"]!=1 or m["gridType"]!="regular_ll"
                    or m["generatingProcessIdentifier"]!=sp2["metadata"]["generatingProcessIdentifier"]
                    or m["md5GridSection"]!=sp2["grid_sha"] or m["surface_code"]!=103
                    or m["units"].replace(" ","") not in ("m**2s**-2","m2s-2","m^2s^-2")):
                    raise ValueError("HP2 witness metadata mismatch")
                raw=e.codes_get_message(gid);name=f"HP2-Z-{h}m-{lead}h.grib2"
                (out/name).write_bytes(raw)
                fields[ident]={"height_m":h,"lead":lead,"offset":offset,"filename":name,"bytes":len(raw),"sha256":sha256(raw).hexdigest(),"metadata":m}
                for k in needed[ident]:
                    ref=points[k];pt=e.codes_grib_find_nearest(gid,*ref["cell"])[0]
                    cell=(round(float(pt["lat"]),6),round((float(pt["lon"])+180)%360-180,6))
                    if tuple(ref["cell"])!=cell:raise ValueError("HP2 witness cell")
                    v=float(pt["value"])/G0
                    if not valid(v) or not -500<v<12000:raise ValueError("HP2 witness QC")
                    samples[k,h,lead]=v
            finally:e.codes_release(gid)
    return fields,samples

def replay(out):
    sp2,points=read_sp2();refs=read_hp2(points,sp2);records=thermal_records()
    needed={}
    for r in records:
        if r["m2h"]["state"]!="EXPERIMENTAL_CONDITIONAL":continue
        k=tuple(r["selected"])
        if tuple(r["cell"])!=tuple(points[k]["cell"]):raise ValueError("thermal cell mismatch")
        for h in r["m2h"]["levels_m"]:needed.setdefault((h,r["lead"]),set()).add(k)
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"HP2.grib2";source=fetch_hp2(path)
        if source["sha256"]!=HP2_SOURCE_SHA or source["bytes"]!=HP2_SOURCE_BYTES:raise ValueError("HP2 original identity changed")
        fields,samples=decode(path,sp2,points,needed,out)
    result=[]
    for r in records:
        row={"station":r["station"],"lead":r["lead"],"conditional_c":r["m2h"]["temperature_c"]}
        if r["m2h"]["state"]!="EXPERIMENTAL_CONDITIONAL":
            result.append({**row,"state":"UNKNOWN","reason":r["m2h"]["reason"]});continue
        k=tuple(r["selected"]);a,b=r["m2h"]["levels_m"];lead=r["lead"]
        za,zb=samples.get((k,a,lead)),samples.get((k,b,lead))
        ta,tb=r["profile_k"][str(a)],r["profile_k"][str(b)]
        target=STATIONS[r["station"]]["elevation_m"]+2
        gp=interpolate_witness(target,za,zb,ta,tb)
        geo=interpolate_witness(target,R*za/(R-za),R*zb/(R-zb),ta,tb) if valid(za) and valid(zb) else {"state":"UNKNOWN","reason":"MISSING_WITNESS","temperature_c":None}
        row.update({"levels_m":[a,b],"target_m":target,"geopotential_m":[za,zb],
                    "reference_delta_m":[za-a-refs[k][20],zb-b-refs[k][20]] if valid(za) and valid(zb) else None,
                    "gp":gp,"spherical_sensitivity":geo,"state":gp["state"]})
        result.append(row)
    zd=STATIONS["ZD"]
    candidates=[{"key":list(k),"distance_m":distance((zd["lat"],zd["lon"]),p["cell"]),"delta_m":zd["elevation_m"]-refs[k][20]} for k,p in points.items() if k[0]=="ZD"]
    report={"schema":"arome-m2h-exact-hp2-witness/1","cycle":CYCLE,"source":source,"thermal_artifact":THERMAL_ARTIFACT,"thermal_receipt_sha256":THERMAL_RECEIPT_SHA,
            "expected_fields":len(needed),"decoded_fields":len(fields),"fields":list(fields.values()),"records":result,
            "witnessed":sum(r["state"]=="EXPERIMENTAL_WITNESSED" for r in result),"zd_candidates":candidates,
            "calibrated":False,"official_vertical_datum_verified":False,"ledger_eligible":False,"m2s_enabled":False,
            "note":"Same exact nominal bracket only; no substitute level or extrapolation; spherical height sensitivity not an observed datum certification. ZD roster diagnostic only, no thresholds changed."}
    raw=json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n"
    (out/"receipt.json").write_text(raw,encoding="utf-8")
    print(json.dumps({k:report[k] for k in ("expected_fields","decoded_fields","witnessed","calibrated")}|{"receipt_sha256":sha256(raw.encode()).hexdigest()}))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    replay(p.parse_args().out)
