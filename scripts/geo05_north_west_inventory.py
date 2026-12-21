"""Pinned OSM geometry audit: mapped objects only, not operator inventory."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

from alp_radiation_preserve import download_original

PIN = (17453988837, 151289, "5fb9c096a5c02c2148d437e56f1eded29eb2157b6b451a36d73b8f8584e1ad09")
RAW = "07e79b97fdd85b597e49be825a0e426de20c3332df8556705a51ba8a254a20f1"
RECEIPT = "af7c240ebb8907b806608b92b3fe0f25dceafc9fb7facbac4a87ed8c6ba9014b"
BOUNDARIES = {"ax":"way/860985207", "ascou":"way/1253414983", "mijanes":"way/1254211056", "camurac":"way/1254156311", "baqueira":"way/1578231369", "cerler":"way/27153705"}

def identity(e):
    return f'{e["type"]}/{e["id"]}'

def coords(e):
    return [(v["lon"],v["lat"]) for v in e["geometry"]]

def replay():
    from shapely.geometry import Polygon, Point, LineString
    from osm_estaciones import asociar_pista
    aid,n,h=PIN
    raw=download_original(aid)
    if len(raw)!=n or sha256(raw).hexdigest()!=h:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("CRC")
        b=z.read("receipt.json");c=z.read("overpass-original.json")
        if sha256(b).hexdigest()!=RECEIPT or sha256(c).hexdigest()!=RAW:raise ValueError("receipt or raw identity")
        r,d=json.loads(b),json.loads(c)
    es={identity(e):e for e in d["elements"]}
    if len(es)!=1396 or len(es)!=len(d["elements"]):raise ValueError("element roster")
    polys={}
    for k,i in BOUNDARIES.items():
        e=es[i]
        if e["tags"]["landuse"]!="winter_sports" or r["boundary_candidates"][k][0]["id"]!=i:raise ValueError("boundary identity")
        p=Polygon(coords(e))
        if not p.is_valid or p.is_empty or coords(e)[0]!=coords(e)[-1]:raise ValueError("invalid polygon")
        polys[k]=p
    pistes={identity(e):e for e in es.values() if e["type"]=="way" and e.get("tags",{}).get("piste:type")=="downhill"}
    cannons={identity(e):e for e in es.values() if e["type"]=="node" and e.get("tags",{}).get("man_made")=="snow_cannon"}
    rows={}
    for k,p in polys.items():
        full=[];partial=[];assets=[];boundary=[]
        for i,e in pistes.items():
            line=LineString(coords(e))
            if p.covers(line):full.append({"osm_id":i,"nombre":e["tags"].get("piste:name") or e["tags"].get("name") or "", "geom":coords(e)})
            elif p.intersects(line):partial.append(i)
        for i,e in cannons.items():
            pt=Point(e["lon"],e["lat"])
            hits=[name for name,poly in polys.items() if poly.contains(pt)]
            if p.touches(pt):boundary.append(i)
            if hits==[k]:
                a=asociar_pista((e["lon"],e["lat"]),full)
                assets.append({"osm_id":i,"lat":e["lat"],"lon":e["lon"],"association":a,"physical_assignment_verified":False})
        rows[k]={"boundary":BOUNDARIES[k],"bbox_lonlat":list(p.bounds),"topology_valid":True,"pistes_fully_covered":len(full),"partial_pistes":sorted(partial),"mapped_cannons":len(assets),"boundary_assets":sorted(boundary),"assets":assets,"actual_installed_cannons":None,"official_inventory":False}
    return {"schema":"geo05-north-west-inventory/1","source_artifact":aid,"raw_sha256":RAW,"licence":"ODbL","attribution":"© OpenStreetMap contributors","domains":rows,"operational":False,"note":"Zero mapped objects is not absence of installed equipment. Point-in-polygon and distance association only; partially intersecting pistes excluded. No actual hydraulic assignment."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    d=replay()
    a.out.write_text(json.dumps(d,sort_keys=True,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:{x:v[x] for x in ("pistes_fully_covered","mapped_cannons","topology_valid")} for k,v in d["domains"].items()}))
