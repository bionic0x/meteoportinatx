"""Fixed same-cycle 0.01 vs 0.025 AROME terrain comparison; no skill claim."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from urllib.request import Request,urlopen
from urllib.parse import urlsplit

from arome_contemporary_orography import CYCLE
from arome_hp2_vertical_witness import read_sp2
from arome_xema_native_m2 import STATIONS, valid
from arome_xema_multicell import distance

URL="https://meteofrance-pnt.s3.rbx.io.cloud.ovh.net/pnt/"+CYCLE+"/arome/001/SP3/arome__001__SP3__00H__"+CYCLE+".grib2"
LIMIT=180*1024**2

def fetch(path):
    n=0;h=sha256()
    with urlopen(Request(URL,headers={"User-Agent":"MeteoPortinatx bounded same-cycle terrain/1"}),timeout=90) as r:
        if urlsplit(r.geturl()).hostname!=urlsplit(URL).hostname or urlsplit(r.geturl()).scheme!="https":raise ValueError("redirect")
        declared=r.headers.get("Content-Length")
        if declared and int(declared)>LIMIT:raise ValueError("size limit")
        with path.open("xb") as o:
            while b:=r.read(1024**2):
                n+=len(b)
                if n>LIMIT:raise ValueError("size limit")
                h.update(b);o.write(b)
        if not n or (declared and n!=int(declared)):raise ValueError("incomplete")
        return {"url":URL,"bytes":n,"sha256":h.hexdigest(),"etag":r.headers.get("ETag")}

def compare(path,out,points):
    import eccodes as e
    fields=[];inventory={}
    with path.open("rb") as f:
        while True:
            off=f.tell();g=e.codes_grib_new_from_file(f)
            if g is None:break
            try:
                key=tuple(e.codes_get(g,k) for k in ("discipline","parameterCategory","parameterNumber","typeOfLevel"))
                inventory[str(key)]=inventory.get(str(key),0)+1
                if key!=(0,3,6,"surface"):continue
                meta={k:e.codes_get(g,k) for k in ("centre","dataDate","dataTime","validityDate","validityTime","endStep","stepType","gridType","units","generatingProcessIdentifier","iDirectionIncrementInDegrees","jDirectionIncrementInDegrees","md5GridSection")}
                if (meta["centre"]!="lfpw" or meta["dataDate"]!=20261220 or meta["dataTime"]!=1200 or meta["validityDate"]!=20261220 or meta["validityTime"]!=1200 or meta["endStep"]!=0 or meta["stepType"]!="instant" or meta["gridType"]!="regular_ll" or meta["units"] not in ("m","gpm") or any(abs(meta[k]-.01)>1e-8 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees")) or e.codes_get_long(g,"typeOfFirstFixedSurface")!=1):
                    raise ValueError("terrain metadata")
                raw=e.codes_get_message(g);name="SP3-001-orography.grib2"
                if fields:raise ValueError("duplicate orography")
                (out/name).write_bytes(raw)
                rows=[]
                for sid,st in sorted(STATIONS.items()):
                    pt=e.codes_grib_find_nearest(g,st["lat"],st["lon"])[0]
                    cell=(round(float(pt["lat"]),6),round((float(pt["lon"])+180)%360-180,6))
                    if abs(cell[0]-st["lat"])>.005001 or abs(cell[1]-st["lon"])>.005001:raise ValueError("grid support")
                    h=float(pt["value"])
                    if not valid(h) or not -500<h<9000:raise ValueError("height QC")
                    coarse=points[(sid,0,0)]
                    rows.append({"station":sid,"declared_m":st["elevation_m"],"fine_cell":cell,"fine_m":h,"fine_distance_m":distance((st["lat"],st["lon"]),cell),"coarse_cell":coarse["cell"],"coarse_m":coarse["height_m"],"coarse_distance_m":distance((st["lat"],st["lon"]),coarse["cell"]),"fine_delta_m":h-st["elevation_m"],"coarse_delta_m":coarse["height_m"]-st["elevation_m"]})
                fields.append({"filename":name,"offset":off,"sha256":sha256(raw).hexdigest(),"bytes":len(raw),"metadata":meta,"rows":rows})
            finally:e.codes_release(g)
    return fields,inventory

def replay(out):
    sp2,points=read_sp2();out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/"SP3.grib2";source=fetch(p);fields,inventory=compare(p,out,points)
    d={"schema":"arome-native-grid-terrain-contrast/1","cycle":CYCLE,"source":source,"coarse_field_sha256":sp2["field_sha256"],"fields":fields,"inventory":inventory,"complete":len(fields)==1,"calibrated":False,"scientific_skill_verified":False,"note":"Nearest native cells and exported surface orography only; resolution is not an independent model skill experiment, no vertical datum or forecast adjustment."}
    raw=json.dumps(d,sort_keys=True,indent=2,allow_nan=False)+"\n";(out/"receipt.json").write_text(raw)
    print(json.dumps({"complete":d["complete"],"rows":fields[0]["rows"] if fields else [],"receipt_sha256":sha256(raw.encode()).hexdigest()}))
    return d

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);replay(p.parse_args().out)
