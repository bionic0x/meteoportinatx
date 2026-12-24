"""Retrospective surface-anchor experiment with independent official orography.

Resultado negativo conservado: la ejecución se detuvo por «official constant mismatch» entre la
orografía oficial y la del modelo. Ver docs/AROME-OUTPUT-VERTICAL-REFERENCE-20261221.md. No usar como prueba de acierto."""
import argparse
from datetime import timedelta
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen
from urllib.parse import urlparse
import zipfile

from arome_xema_native_m2 import STATIONS, INIT, LEVELS, EXPECTED, bracket, valid
from arome_xema_multicell import targets, distance, decode, RADIUS_M, MAX_TERRAIN_DELTA_M
from arome_thermal_preserve import PINS, verify
from alp_radiation_preserve import download_original

# Source: Météo-France official constant grid resource, linked from AROME
# documentation 621019138. A current constant grid must match the archived
# SP2 field at every sampled cell; a newer grid is not assumed equivalent.
CONSTANT_URL = "https://www.data.gouv.fr/api/1/datasets/r/2ea15b4c-36e1-47ba-98d3-43c09c9aef65"
MAX_CONSTANT_BYTES = 32 * 1024**2
TERRAIN_TOLERANCE_M = 1.0
ANCHOR_MAX_GAP_M = 500.0


def fetch_constant(path):
    digest=sha256()
    size=0
    with urlopen(Request(CONSTANT_URL,headers={"User-Agent":"MeteoPortinatx bounded orography audit/1"}),timeout=90) as response:
        final=response.geturl()
        if urlparse(final).scheme!="https":
            raise ValueError("unexpected constant transport")
        with path.open("xb") as f:
            while block:=response.read(1024**2):
                size+=len(block)
                if size>MAX_CONSTANT_BYTES:raise ValueError("constant byte limit")
                digest.update(block)
                f.write(block)
    if size==0:raise ValueError("empty constant")
    return {"source":CONSTANT_URL,"resolved_url":final,"bytes":size,"sha256":digest.hexdigest()}


def constant_geometry(path, points):
    import eccodes as e
    result={}
    inventory=[]
    with path.open("rb") as f:
        while True:
            gid=e.codes_grib_new_from_file(f)
            if gid is None:break
            try:
                short=e.codes_get(gid,"shortName")
                name=e.codes_get(gid,"name")
                units=e.codes_get(gid,"units")
                level=e.codes_get(gid,"typeOfLevel")
                metadata={"short_name":short,"name":name,"units":units,"level":level,
                          "discipline":e.codes_get(gid,"discipline"),
                          "category":e.codes_get(gid,"parameterCategory"),
                          "number":e.codes_get(gid,"parameterNumber")}
                inventory.append(metadata)
                if short not in ("h","orog","gh") or units not in ("m","gpm") or level!="surface":
                    continue
                if result or e.codes_get(gid,"gridType")!="regular_ll" or any(
                        abs(e.codes_get(gid,k)-.025)>1e-8 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees")):
                    raise ValueError("ambiguous constant or incompatible grid")
                field_sha=sha256(e.codes_get_message(gid)).hexdigest()
                for key,(lat,lon) in points.items():
                    pt=e.codes_grib_find_nearest(gid,lat,lon)[0]
                    cell=(round(float(pt["lat"]),6),round((float(pt["lon"])+180)%360-180,6))
                    if abs(cell[0]-lat)>.012501 or abs(cell[1]-lon)>.012501:raise ValueError("constant cell mismatch")
                    height=float(pt["value"])
                    if not valid(height) or not -500<height<9000:raise ValueError("invalid constant height")
                    result[key]={"cell":cell,"height_m":height,"field_sha256":field_sha}
            finally:e.codes_release(gid)
    if set(result)!=set(points):raise ValueError("missing official relief field")
    return result,inventory


def verify_geometry(geometry,constant):
    if not geometry or set(geometry)!=set(constant):raise ValueError("geometry inventory mismatch")
    errors=[]
    for key,g in geometry.items():
        c=constant[key]
        if g["cell"]!=c["cell"]:raise ValueError("geometry cell mismatch")
        if not valid(g["height_m"]) or not valid(c["height_m"]):raise ValueError("invalid terrain")
        errors.append(abs(g["height_m"]-c["height_m"]))
    return {"matches":sum(x<=TERRAIN_TOLERANCE_M for x in errors),"expected":len(errors),
            "max_abs_delta_m":max(errors),"verified":max(errors)<=TERRAIN_TOLERANCE_M}


def anchor(row,terrain,target):
    """No extrapolation; preserve signed modeled surface-layer gradient."""
    unknown={"state":"UNKNOWN","temperature_c":None}
    if not all(valid(x) for x in (terrain,target,row.get("sp"),row.get("t2m"))):
        return {**unknown,"reason":"MISSING_SUPPORT"}
    if not 55000<row["sp"]<=110000 or not 180<row["t2m"]<330:
        return {**unknown,"reason":"SURFACE_QC"}
    base=terrain+2
    if target<base:return {**unknown,"reason":"BELOW_2M_ANCHOR"}
    strict=bracket(row,target)
    if strict["state"]=="EXPERIMENTAL":
        return {**strict,"method":"M2_PRESSURE_ONLY"}
    levels=row.get("levels",{})
    p=next((x for x in LEVELS if x<row["sp"]/100),None)
    if p is None:return {**unknown,"reason":"NO_PRESSURE_LEVEL"}
    v=levels.get(p,{})
    if not valid(v.get("t")) or not 180<v["t"]<330 or not valid(v.get("z")):
        return {**unknown,"reason":"FIRST_LEVEL_QC"}
    upper=v["z"]/9.80665
    gap=upper-base
    if not 0<gap<=ANCHOR_MAX_GAP_M or not base<=target<=upper:
        return {**unknown,"reason":"OUTSIDE_ANCHOR_SUPPORT","gap_m":gap}
    fraction=(target-base)/gap
    gradient=(v["t"]-row["t2m"])/gap*1000
    return {"state":"EXPERIMENTAL","method":"M2_SURFACE_ANCHOR","temperature_c":row["t2m"]+fraction*(v["t"]-row["t2m"])-273.15,
            "surface_temperature_c":row["t2m"]-273.15,"first_level_temperature_c":v["t"]-273.15,
            "surface_height_m":base,"first_level_height_m":upper,"first_pressure_hpa":p,
            "gap_m":gap,"gradient_c_km":gradient,
            "layer_inversion":gradient>0,"fraction":fraction}


def choose(sid,geometry):
    station=STATIONS[sid]
    loc=(station["lat"],station["lon"])
    z=station["elevation_m"]
    possible=[]
    for key,g in geometry.items():
        if key[0]!=sid:continue
        d=distance(loc,g["cell"])
        dz=z-g["height_m"]
        if 0<=dz<=MAX_TERRAIN_DELTA_M and d<=RADIUS_M:
            possible.append((dz,d,key))
    return min(possible)[2] if possible else None


def replay(out,download=download_original):
    rows,geometry,packages={}, {}, {}
    points=targets()
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        const=folder/"constant.grib2"
        receipt=fetch_constant(const)
        constant,inventory=constant_geometry(const,points)
        # Preserve the exact public constant, not just its hash.
        (out/"constant.grib2").write_bytes(const.read_bytes())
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
                    if result["selected_fields"]!=EXPECTED[package]:raise ValueError("thermal field count")
                    packages[package]={**identity,"artifact_id":aid,"zip_sha256":pin["sha"],
                                       "selected_fields":result["selected_fields"],
                                       "terrain_fields":result["terrain_fields"]}
                    path.unlink()
            del raw
    if set(packages)!=set(EXPECTED) or set(rows)!={(p,h) for p in points for h in range(7)}:
        raise ValueError("incomplete thermal inventory")
    geom=verify_geometry(geometry,constant)
    records=[]
    for sid,s in STATIONS.items():
        selected=choose(sid,geometry) if geom["verified"] else None
        for lead in range(7):
            nearest=rows[(sid,0,0),lead]
            record={"station":sid,"lead_h":lead,"valid_utc":(INIT+timedelta(hours=lead)).isoformat(),
                    "target_height_m":s["elevation_m"]+2,"nearest_cell":nearest["cell"],
                    "nearest_m0_c":nearest["t2m"]-273.15,
                    "nearest_m2":bracket(nearest,s["elevation_m"]+2),
                    "selected_offset":list(selected[1:]) if selected else None,
                    "m0_c":None,"m1_c":None,"m2s":{"state":"UNKNOWN","reason":"NO_VERIFIED_TERRAIN_CELL","temperature_c":None}}
            if selected:
                row=rows[selected,lead]
                g=geometry[selected]
                if row["cell"]!=g["cell"]:raise ValueError("selected cell mismatch")
                t=row["t2m"]-273.15
                record.update(selected_cell=row["cell"],terrain_m=g["height_m"],
                              terrain_source=g,constant_source=constant[selected],
                              source_fields=row["sources"],m0_c=t,
                              m1_c=t-.0065*(s["elevation_m"]-g["height_m"]),
                              m2s=anchor(row,g["height_m"],s["elevation_m"]+2))
            records.append(record)
    supported=[r for r in records if r["m2s"]["state"]=="EXPERIMENTAL"]
    report={"schema":"arome-xema-m2s/1","cycle":INIT.isoformat(),"constant":receipt,
            "constant_inventory":inventory,"geometry":geom,"packages":packages,
            "records":records,"expected":28,"supported":len(supported),
            "surface_anchors":sum(r["m2s"]["method"]=="M2_SURFACE_ANCHOR" for r in supported),
            "pressure_only":sum(r["m2s"]["method"]=="M2_PRESSURE_ONLY" for r in supported),
            "layer_inversions":sum(r["m2s"].get("layer_inversion") is True for r in supported),
            "anchor_max_gap_m":ANCHOR_MAX_GAP_M,"terrain_tolerance_m":TERRAIN_TOLERANCE_M,
            "matched_observations":0,"calibrated":False,"retrospective":True,"ledger_eligible":False,
            "note":"Fixed terrain below station; geometric-vs-geopotential datum not independently established at instrument, no correction for cold pooling. Modeled inversion flag is layer mean, not observed inversion."}
    raw=json.dumps(report,sort_keys=True,allow_nan=False,indent=2)+"\n"
    (out/"receipt.json").write_text(raw,encoding="utf-8")
    print(json.dumps({k:report[k] for k in ("geometry","expected","supported","surface_anchors","pressure_only","layer_inversions","calibrated")} | {"receipt_sha256":sha256(raw.encode()).hexdigest()}))
    if not geom["verified"]:raise ValueError("official constant mismatch, no M2S promotion")
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    replay(p.parse_args().out)
