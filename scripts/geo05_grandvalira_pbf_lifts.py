#!/usr/bin/env python3
"""Dated Geofabrik PBF, candidate lift topology; no routing or opening inference."""
import argparse
import hashlib
import json
import math
import re
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

NAME="andorra-261215.osm.pbf"
BASE="https://download.geofabrik.de/europe/andorra/"
BOUNDARY_BLOB="36b6df6bde2cdbf3bf6f1865224ef3622a4e7e62"
BOUNDARY_ID="way/1575511238"
BBOX=(42.497,1.591,42.600,1.756)
LIFT_TYPES={"cable_car","gondola","chair_lift","mixed_lift","drag_lift","t-bar","j-bar","platter","rope_tow","magic_carpet"}
MAX_PBF=16*1024*1024


def get(url,limit):
    req=urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx-GEO05-research/0.1"})
    with urllib.request.urlopen(req,timeout=45) as response:
        if response.status!=200 or int(response.headers.get("Content-Length",0))>limit:
            raise ValueError("Unexpected HTTP status or size")
        raw=response.read(limit+1)
    if len(raw)>limit or not raw:
        raise ValueError("Invalid response size")
    return raw


def verify(raw,checksum):
    text=checksum.decode("ascii").strip()
    m=re.fullmatch(r"([0-9a-fA-F]{32})\s+\*?"+re.escape(NAME),text)
    if not m or hashlib.md5(raw,usedforsecurity=False).hexdigest()!=m[1].lower():
        raise ValueError("Published MD5 mismatch")
    return hashlib.sha256(raw).hexdigest()


def boundary(path):
    raw=path.read_bytes()
    blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw,usedforsecurity=False).hexdigest()
    if blob!=BOUNDARY_BLOB:
        raise ValueError(f"Frozen boundary blob changed: actual={blob}; expected={BOUNDARY_BLOB}")
    features=[f for f in json.loads(raw)["features"] if f["geometry"]["type"]=="Polygon"]
    if len(features)!=1:
        raise ValueError("Unexpected frozen polygon")
    ring=features[0]["geometry"]["coordinates"]
    if len(ring)!=1 or len(ring[0])<4 or ring[0][0]!=ring[0][-1]:
        raise ValueError("Invalid boundary")
    return ring[0]


def inside(point,ring):
    x,y=point
    result=False
    for (a,b),(c,d) in zip(ring,ring[1:]):
        cross=(x-a)*(d-b)-(y-b)*(c-a)
        if abs(cross)<1e-12 and min(a,c)-1e-10<=x<=max(a,c)+1e-10 and min(b,d)-1e-10<=y<=max(b,d)+1e-10:
            return True
        if (b>y)!=(d>y) and x<(c-a)*(y-b)/(d-b)+a:
            result=not result
    return result


def spatial(coords,ring):
    """Vertex evidence only, not a proof of polygon containment or membership."""
    south,west,north,east=BBOX
    if max(p[0] for p in coords)<west or min(p[0] for p in coords)>east or max(p[1] for p in coords)<south or min(p[1] for p in coords)>north:
        return None
    n=sum(inside(p,ring) for p in coords)
    return "ALL_VERTICES_INSIDE" if n==len(coords) else "MIXED_VERTICES" if n else "BBOX_OVERLAP_NO_INSIDE_VERTEX"


def inactive(tags):
    return any(k.startswith(("disused:","abandoned:","construction:","demolished:","removed:")) and ("aerialway" in k or "piste" in k) for k in tags) or any(tags.get(k)=="yes" for k in ("disused","abandoned","construction","demolished"))


def length(coords):
    total=0.
    for (x,y),(a,b) in zip(coords,coords[1:]):
        h=math.sin(math.radians(b-y)/2)**2+math.cos(math.radians(y))*math.cos(math.radians(b))*math.sin(math.radians(a-x)/2)**2
        total+=2*6371000*math.asin(math.sqrt(min(1.,h)))
    return total


def classify(ways,ring):
    kept=[]
    excluded=Counter()
    nodes={}
    ids=set()
    for w in ways:
        tags=w["tags"]
        lift=tags.get("aerialway")
        kind="lift" if lift in LIFT_TYPES else "piste" if tags.get("piste:type")=="downhill" else None
        if kind is None:
            continue
        if w["id"] in ids:
            raise ValueError("Duplicate way identity")
        ids.add(w["id"])
        if inactive(tags):
            excluded["lifecycle"]+=1
            continue
        nn=w["nodes"];coords=w["coords"]
        if len(nn)!=len(coords) or len(nn)<2 or any(p is None for p in coords):
            excluded["missing_node_geometry_extractwide"]+=1
            continue
        status=spatial(coords,ring)
        if status is None:
            excluded["outside_bbox"]+=1
            continue
        for n,p in zip(nn,coords):
            if n in nodes and nodes[n]!=p:
                raise ValueError("Conflicting node coordinates")
            nodes[n]=p
        kept.append({"osm_id":w["id"],"kind":kind,"type":lift if kind=="lift" else "downhill",
                     "name":tags.get("piste:name") or tags.get("name"),"nodes":nn,
                     "spatial_status":status,"length_m":length(coords),"operational_status":None})
    pistes=[w for w in kept if w["kind"]=="piste"]
    lifts=[w for w in kept if w["kind"]=="lift"]
    by_node={}
    for w in pistes:
        for n in set(w["nodes"]):
            by_node.setdefault(n,[]).append(w["osm_id"])
    connections=[]
    for w in lifts:
        for k,i in (("first",0),("last",-1)):
            n=w["nodes"][i]
            connections.append({"lift_way":w["osm_id"],"end":k,"node":n,"shared_piste_ways":sorted(by_node.get(n,[])),
                                "transfer_permission":None})
    return {"ways":kept,"nodes":[{"id":n,"lon":p[0],"lat":p[1]} for n,p in sorted(nodes.items())],
            "endpoint_connections":connections,"excluded":dict(excluded),
            "summary":{"piste_ways":len(pistes),"lift_ways":len(lifts),
                       "lift_types":dict(Counter(w["type"] for w in lifts)),
                       "lift_spatial_status":dict(Counter(w["spatial_status"] for w in lifts)),
                       "endpoints":len(connections),"shared_endpoint_records":sum(bool(c["shared_piste_ways"]) for c in connections)}}


def read_pbf(path):
    import osmium
    class Handler(osmium.SimpleHandler):
        def __init__(self):
            super().__init__()
            self.ways=[]
        def way(self,w):
            tags=dict(w.tags)
            if tags.get("aerialway") not in LIFT_TYPES and tags.get("piste:type")!="downhill":
                return
            self.ways.append({"id":w.id,"tags":tags,"nodes":[n.ref for n in w.nodes],
                              "coords":[(n.lon,n.lat) if n.location.valid() else None for n in w.nodes]})
    with osmium.io.Reader(str(path)) as reader:
        h=reader.header()
        metadata={k:h.get(k) for k in ("osmosis_replication_timestamp","osmosis_replication_sequence_number","osmosis_replication_base_url","generator")}
    handler=Handler()
    handler.apply_file(str(path),locations=True,idx="flex_mem")
    return handler.ways,metadata


def run(out,geo):
    out.mkdir(parents=True,exist_ok=True)
    receipt={"schema":"geo05-grandvalira-pbf-topology/1","operational":False,"status":"UNKNOWN",
             "source_url":BASE+NAME,"checksum_url":BASE+NAME+".md5","boundary_git_blob":BOUNDARY_BLOB,
             "boundary_osm_id":BOUNDARY_ID,"bbox":BBOX,"source_sha256":None,"official_lift_inventory":None,
             "limitations":["Country extract may omit cross-border geometry; completeness unverified.",
                "Frozen resort boundary and bbox classify candidate vertex evidence only.",
                "OSM ways not official unique lift installations; no inferred operational direction or permissions.",
                "Exact shared OSM node only; absence is not evidence that transfer is impossible.",
                "Separate dated extract; no matching by proximity or merging with frozen November graph.",
                "© OpenStreetMap contributors; ODbL; extract by Geofabrik."]}
    try:
        ring=boundary(geo)
        check=get(BASE+NAME+".md5",1024)
        (out/(NAME+".md5")).write_bytes(check)
        raw=get(BASE+NAME,MAX_PBF)
        p=out/NAME
        p.write_bytes(raw)
        receipt["source_sha256"]=verify(raw,check)
        receipt["source_bytes"]=len(raw)
        ways,meta=read_pbf(p)
        d=classify(ways,ring)
        receipt.update(pbf_header=meta,summary=d["summary"],excluded=d["excluded"])
        d.update(schema="geo05-grandvalira-pbf-topology/1",operational=False,source_sha256=receipt["source_sha256"],
                 boundary_git_blob=BOUNDARY_BLOB,limitations=receipt["limitations"])
        (out/"topology.json").write_text(json.dumps(d,ensure_ascii=False,allow_nan=False)+"\n")
        receipt["status"]="CAPTURED_CANDIDATES" if d["summary"]["lift_ways"] and d["summary"]["piste_ways"] else "UNKNOWN_INSUFFICIENT_GEOMETRY"
    except (OSError,ValueError,TypeError,KeyError,RuntimeError) as e:
        receipt.update(error=type(e).__name__,reason=str(e)[:300],http_status=getattr(e,"code",None))
    receipt["acquired_utc"]=datetime.now(timezone.utc).isoformat()
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:receipt.get(k) for k in ("status","source_sha256","source_bytes","pbf_header","summary","error","reason")}))
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir",type=Path,required=True)
    p.add_argument("--boundary",type=Path,required=True)
    a=p.parse_args()
    run(a.out_dir,a.boundary)
