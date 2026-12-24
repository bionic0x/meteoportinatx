"""Public-grid EGM2008->EGM96 sensitivity on exact frozen GEO05 candidate coordinates.
AROME's exported vertical datum is NOT certified by this transformation.
"""
import argparse
from collections import Counter
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener
import zipfile

from alp_radiation_preserve import download_original

SOURCE=(17463857080,44272,"0eef9144e2ae0b5c558976017a4c9d816a945bb38e1537f6d8eef41bed086b90")
CDN="https://cdn.proj.org/"
NAMES=("us_nga_egm08_25.tif","us_nga_egm96_15.tif")
CAP=100*1024*1024

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def fetch(name,limit):
    if name not in ("files.geojson",*NAMES):raise ValueError("fixed public source")
    url=CDN+name
    with build_opener(NoRedirect()).open(Request(url,headers={"User-Agent":"MeteoPortinatx geoid research/1"}),timeout=90) as r:
        if r.status!=200 or r.geturl()!=url:raise ValueError("unexpected source")
        raw=r.read(limit+1)
    if not raw or len(raw)>limit:raise ValueError("bounded response")
    return raw

def frozen():
    aid,n,h=SOURCE;raw=download_original(aid)
    if len(raw)!=n or sha256(raw).hexdigest()!=h:raise ValueError("candidate archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.namelist()!=["receipt.json"] or z.testzip() is not None:raise ValueError("candidate archive CRC")
        d=json.loads(z.read("receipt.json"))
    if d["schema"]!="geo05-glo30-672-shadow/1" or d["operational"] or d["candidate_count"]!=672 or len(d["rows"])!=672:raise ValueError("candidate contract")
    if len({r["osm_id"] for r in d["rows"]})!=672 or Counter(r["site"] for r in d["rows"])!={"ax":141,"baqueira":531}:raise ValueError("candidate roster")
    return d["rows"]

def main(out):
    import pyproj
    from pyproj.transformer import TransformerGroup
    from pyproj.aoi import AreaOfInterest
    out.mkdir(parents=True,exist_ok=False)
    grid=out/"grids";grid.mkdir()
    raw=fetch("files.geojson",16*1024*1024)
    (out/"catalogue.geojson").write_bytes(raw)
    features=json.loads(raw)["features"]
    receipts=[]
    for name in NAMES:
        pp=[x["properties"] for x in features if x["properties"].get("name")==name]
        if len(pp)!=1:raise ValueError("grid catalogue identity")
        p=pp[0];digest=p.get("sha256sum")
        size=p.get("file_size")
        if not isinstance(digest,str) or len(digest)!=64 or type(size)!=int or not 0<size<=CAP or p.get("url")!=CDN+name:
            raise ValueError("missing provider integrity metadata")
        b=fetch(name,size)
        if len(b)!=size or sha256(b).hexdigest()!=digest:raise ValueError("grid digest")
        (grid/name).write_bytes(b)
        receipts.append({"name":name,"bytes":size,"sha256":digest,"url":CDN+name})
    pyproj.network.set_network_enabled(False)
    pyproj.datadir.append_data_dir(grid)
    aoi=AreaOfInterest(.8,42.5,2.2,42.9)
    def transform(a,b):
        g=TransformerGroup(a,b,always_xy=True,area_of_interest=aoi,allow_ballpark=False)
        if not g.best_available or not g.transformers:raise ValueError("no non-ballpark vertical transformation")
        t=g.transformers[0]
        if not all(name in t.definition for name in NAMES):raise ValueError("unexpected grid operation")
        return t
    f=transform("EPSG:4326+3855","EPSG:4326+5773")
    back=transform("EPSG:4326+5773","EPSG:4326+3855")
    rows=[];stats={}
    for r in frozen():
        x,y,h=r["lon"],r["lat"],r["dem"]["z_m"]
        if not (.8<x<2.2 and 42.5<y<42.9 and math.isfinite(h)):raise ValueError("candidate position")
        xx,yy,z=f.transform(x,y,h,errcheck=True)
        bx,by,bh=back.transform(xx,yy,z,errcheck=True)
        if not all(math.isfinite(a) for a in (xx,yy,z,bx,by,bh)) or max(abs(xx-x),abs(yy-y),abs(bx-x),abs(by-y))>1e-8 or abs(bh-h)>1e-6:raise ValueError("roundtrip or horizontal displacement")
        row={"site":r["site"],"osm_id":r["osm_id"],"lat":y,"lon":x,"egm2008_m":h,"egm96_hypothesis_m":z,"shift_m":z-h,"roundtrip_error_m":bh-h,"grids":{}}
        for g in ("001","0025"):
            a=r["models"][g]["delta_dsm_minus_native_m"];b=z-r["models"][g]["native_terrain_m"]
            if abs((b-a)-(z-h))>1e-7:raise ValueError("height consistency")
            row["grids"][g]={"nominal_agl_m":a,"hypothetical_agl_m":b,"nominal_supported":10<=a<=625,"hypothetical_supported":10<=b<=625}
        rows.append(row)
    for site in ("ax","baqueira","all"):
        rr=[r for r in rows if site=="all" or r["site"]==site]
        shifts=[r["shift_m"] for r in rr]
        stats[site]={"n":len(rr),"shift_min_m":min(shifts),"shift_max_m":max(shifts),"shift_mean_m":sum(shifts)/len(shifts),"max_roundtrip_error_m":max(abs(r["roundtrip_error_m"]) for r in rr)}
        for g in ("001","0025"):
            a=[r["grids"][g] for r in rr]
            stats[site][g]={"nominal_supported":sum(r["nominal_supported"] for r in a),"hypothetical_supported":sum(r["hypothetical_supported"] for r in a),"classification_changed":sum(r["nominal_supported"]!=r["hypothetical_supported"] for r in a)}
    report={"schema":"geo05-egm96-hypothesis-witness/1","catalogue_sha256":sha256(raw).hexdigest(),"grids":receipts,
            "source_sha256":SOURCE[2],"pyproj_version":pyproj.__version__,"proj_version":pyproj.proj_version_str,
            "operation":f.definition,"stats":stats,"rows":rows,"arome_vertical_datum_verified":False,
            "operational":False,"thermodynamic_values_generated":0,
            "note":"EGM96 hypothesis only; GMTED2010 source does not prove current AROME exported reference. Geoid shift cannot correct model-smoothed orography, DSM vegetation or missing profiles."}
    (out/"receipt.json").write_text(json.dumps(report,sort_keys=True,allow_nan=False,indent=2)+"\n")
    print(json.dumps({"stats":stats,"grids":receipts},sort_keys=True))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    main(p.parse_args().out)
