"""Prepare hash-pinned Portinatx A/B/C SNAP graphs and verify full-resolution coast.
Does not execute SNAP or certify datum. Requires archived Mac mosaic bytes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from pyproj import Transformer
from shapely import make_valid
from shapely.geometry import Polygon, box
from shapely.ops import transform, unary_union

TEMPLATES = {
    "RD": "0d8811bc65eb35b0659150aae37c6e20ab30ab54284ccf2b772df83e33749f86",
    "RTC": "e0217e0d120b8eb3104dc739a743b4e45b414de6e7d2a150fe84fa6831fe86ff",
}
DEM = {
    "B": "237c02eca6d76aa388cd39808d4d52e0d0bb3901094c799718aca1ea2ea79217",
    "C": "494dcc351f7dbccda5e1a6250cbbf49e1474b291ebc4dcb4586f9edd47f3d5df",
}
MISSING = [(38,2),(38,3),(38,4),(40,1),(40,2)]
PARAMETERS = ("externalDEMFile", "externalDEMNoDataValue", "externalDEMApplyEGM", "demName")
RECEIPT_SHA = "6b8c070d841aa519a59069ff6c18823284bf329b5cf3eaa86747effb3781e9a4"
PROVENANCE_SHA = "74b107289c3dee4a1925dd5da744c6da2f9cad0209440d474acd39b7033645d5"


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def coast(directory):
    data_path = directory/"gshhs_f.dat"
    meta_path = directory/"gshhsmeta_f.dat"
    data = data_path.read_bytes()
    polys = []
    for line in meta_path.read_text().splitlines():
        level, _, n, south, north, offset, length, _ = line.split()
        if int(level)!=1 or float(north)<36 or float(south)>43:
            continue
        n, offset, length = int(n), int(offset), int(length)
        require(n>=3 and length==8*n and offset>=0 and offset+length<=len(data),"Malformed coast record")
        xy = np.frombuffer(data,dtype="<f4",count=2*n,offset=offset).reshape(-1,2)
        require(np.isfinite(xy).all(),"Nonfinite coast coordinates")
        if xy[:,0].max() < -2 or xy[:,0].min()>7:
            continue
        poly = make_valid(Polygon(xy)).intersection(box(-2,36,7,43))
        if not poly.is_empty:
            polys.append(poly)
    require(len(polys)>10,"Incomplete regional land geometry")
    project = Transformer.from_crs(4326,32631,always_xy=True).transform
    land = transform(project,unary_union(polys))
    rows = []
    d = 1/7200
    for i,j in MISSING:
        tile = transform(project,box(j-d,i+d,j+1-d,i+1+d))
        overlap = tile.intersection(land).area
        distance = tile.distance(land)
        rows.append(dict(lat=i,lon=j,overlap_m2=overlap,distance_m=distance))
    return dict(data_sha256=sha(data_path),meta_sha256=sha(meta_path),land_polygons=len(polys),
                resolution="full_requested",tiles=rows,
                gate_pass=all(r["overlap_m2"]==0 and r["distance_m"]>=1000 for r in rows))


def graph(raw, mode, scenario):
    require(hashlib.sha256(raw).hexdigest()==TEMPLATES[mode],"Template mismatch")
    if scenario=="A":
        return raw
    root = ET.fromstring(raw)
    nodes = [n for n in root.findall("node") if n.findtext("operator") in ("Terrain-Correction","Terrain-Flattening")]
    require(len(nodes)==(2 if mode=="RTC" else 1),"Terrain operator count mismatch")
    for node in nodes:
        p = node.find("parameters")
        require(p.findtext("demName")=="Copernicus 30m Global DEM","Unexpected DEM")
        p.find("demName").text = "External DEM"
        for name,value in (("externalDEMFile","$"+"{dem}"),("externalDEMNoDataValue","-32768"),("externalDEMApplyEGM","false")):
            require(p.find(name) is None,"Unexpected original external parameter")
            ET.SubElement(p,name).text=value
    root.set("id","MeteoPortinatx-DEM-"+scenario+"-"+mode)
    ET.indent(root)
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("templates","mosaics","gshhs","help-dir","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    require(not a.out.exists(),"Output already exists")
    require(sha(a.mosaics/"mosaic_receipt.json")==RECEIPT_SHA,"Mac receipt mismatch")
    require(sha(a.mosaics/"PORTINATX_DEM_provenance.tif")==PROVENANCE_SHA,"Provenance mismatch")
    for k,h in DEM.items():
        require(sha(a.mosaics/f"PORTINATX_DEM_{k}.tif")==h,"DEM mismatch "+k)
    a.out.mkdir(parents=True,exist_ok=False)
    coastal=coast(a.gshhs)
    (a.out/"coast_receipt.json").write_text(json.dumps(coastal,indent=2,allow_nan=False))
    require(coastal["gate_pass"],"Full-resolution coast gate failed; inspect receipt")
    helps={}
    for op in ("Terrain-Correction","Terrain-Flattening"):
        path=a.help_dir/(op+".txt")
        t=path.read_text()
        require(all(name in t for name in PARAMETERS),"Installed operator help lacks required parameters: "+op)
        helps[op]=sha(path)
    hashes={}
    for mode in TEMPLATES:
        raw=(a.templates/("dual_"+mode+".xml")).read_bytes()
        for scenario in ("A","B","C"):
            name=f"{scenario}_{mode}.xml"
            data=graph(raw,mode,scenario)
            (a.out/name).write_bytes(data)
            hashes[name]=sha(a.out/name)
    receipt=dict(schema="sar-dem-snap-abc-v1",mosaic_receipt_sha256=RECEIPT_SHA,dem_sha256=DEM,
                 template_sha256=TEMPLATES,graph_sha256=hashes,operator_help_sha256=helps,
                 coast_receipt_sha256=sha(a.out/"coast_receipt.json"),
                 full_scene_operator_extent_verified=False,snap_replay_verified=False,
                 datum_verified=False,operational=False,ledger_eligible=False)
    (a.out/"abc_graph_receipt.json").write_text(json.dumps(receipt,indent=2))
    print("SAR_DEM_ABC_GRAPHS_READY")


if __name__=="__main__":
    main()
