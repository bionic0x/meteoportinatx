"""Offline, candidate-cell-driven WCS acquisition plan. Never sends requests."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
from urllib.parse import urlencode
import zipfile

PIN=(18694,"5b3d3eefcd51597d212bec9d052728fe99a6539d4fd759d2790661919ceff827")
LEVELS=(10,20,35,50,75,100,150,200,250,375,500,625)
FIELDS={"t":"TEMPERATURE__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND",
        "tw":"WET_BULB_TEMPERATURE__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND",
        "rh":"RELATIVE_HUMIDITY__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND",
        "p":"PRESSURE__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND",
        "terrain":"GEOMETRIC_HEIGHT__GROUND_OR_WATER_SURFACE"}
BASE="https://public-api.meteofrance.fr/public/arome/1.0/wcs/MF-NWP-HIGHRES-AROME-0025-FRANCE-WCS/GetCoverage"
EXPECTED={"ax":(141,4),"baqueira":(531,10)}

def load(path):
    b=path.read_bytes()
    if (len(b),sha256(b).hexdigest())!=PIN:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        if z.namelist()!=["receipt.json"] or z.testzip() is not None:raise ValueError("archive roster")
        return json.loads(z.read("receipt.json"))

def plan(receipt,cycle):
    t=datetime.fromisoformat(cycle.replace("Z","+00:00"))
    if t.utcoffset()!=timezone.utc.utcoffset(t) or t.minute or t.second or t.microsecond or t.hour not in (0,6,12,18):
        raise ValueError("explicit UTC synoptic cycle required")
    if receipt["schema"]!="geo05-native-profile-support/1" or receipt["absolute_datum_verified"] is not False or receipt["operational"] or len(receipt["rows"])!=672:
        raise ValueError("candidate contract")
    if len({r["osm_id"] for r in receipt["rows"]})!=672:raise ValueError("duplicate candidates")
    if set(r["site"] for r in receipt["rows"])!=set(EXPECTED):raise ValueError("domain roster")
    out=[];domains={}
    for site,(n,m) in EXPECTED.items():
        rows=[r["grids"]["0025"] for r in receipt["rows"] if r["site"]==site]
        cells=sorted(set(tuple(r["cell"]) for r in rows))
        if (len(rows),len(cells))!=(n,m):raise ValueError("cell roster")
        if any(abs(x*40-round(x*40))>1e-6 for c in cells for x in c):raise ValueError("native grid alignment")
        # Small half-cell halo; explicit coverage identity checked on returned cells.
        south=min(c[0] for c in cells)-.0125;north=max(c[0] for c in cells)+.0125
        west=min(c[1] for c in cells)-.0125;east=max(c[1] for c in cells)+.0125
        box=[round(v,5) for v in (west,south,east,north)]
        nominal=[r["nominal_dsm_minus_model_m"] for r in rows]
        domains[site]={"cells":cells,"bbox_lonlat":box,"candidates":n,
                       "nominal_below_10":sum(h<10 for h in nominal),
                       "nominal_10_to_625":sum(10<=h<=625 for h in nominal),
                       "nominal_above_625":sum(h>625 for h in nominal)}
        requests=[("terrain",None),("t",2),("tw",2),("rh",2)]
        requests.extend((f,h) for h in LEVELS for f in ("t","tw","rh","p"))
        for f,h in requests:
            q=[("service","WCS"),("version","2.0.1"),
               ("coverageid",FIELDS[f]+"___"+t.strftime("%Y-%m-%dT%H.%M.%SZ")),
               ("subset","time(0)")]
            if h is not None:q.append(("subset",f"height({h})"))
            q += [("subset",f"lat({box[1]},{box[3]})"),("subset",f"long({box[0]},{box[2]})"),("format","application/wmo-grib")]
            out.append({"site":site,"field":f,"height_agl_m":h,"grid":"0025",
                        "cycle":t.isoformat(),"lead_h":0,"url":BASE+"?"+urlencode(q)})
    if len(out)!=104 or len({r["url"] for r in out})!=104:raise ValueError("request cap")
    return {"schema":"geo05-native-profile-request-plan/1","domains":domains,
            "requests":out,"max_coverage_requests":104,"requests_executed":0,
            "cycle_availability_verified":False,"datum_verified":False,
            "native_pressure_at_2m_verified":False,"operational":False,
            "acceptance":"Require advertised coverage and cycle, GRIB parameter/level/grid/time/units checks, exact native cells, complete common T/Tw/RH/P support. Compare new terrain with frozen terrain before reusing nominal heights. No interpolation until datum is certified; no extrapolation below 10 m. 2 m fields diagnostic only."}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--receipt-zip",type=Path,required=True)
    p.add_argument("--cycle",required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=plan(load(a.receipt_zip),a.cycle)
    with a.out.open("x",encoding="utf-8") as f:json.dump(d,f,sort_keys=True,allow_nan=False,indent=2);f.write("\n")
