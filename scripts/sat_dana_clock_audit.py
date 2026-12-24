"""Offline audit of the frozen MTG-LI DANA archive; never shift flash times."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import zipfile

PIN="bf790ece2030e77ec27cf4b249428dd957dcb77836b45b26e2da0cd491adea04"
MEMBER="9799fc62ea1bd3e19a2a06c4e8490bf054b88adacd58eb54c966e3b4f673f342"
START=datetime(2026,10,17,tzinfo=timezone.utc).timestamp()
END=START+4*86400
RADII=(10,30,60,120,250)
CENTER=(39.11,1.52)


def distance(lat,lon):
    a=math.sin(math.radians(lat-CENTER[0])/2)**2
    a+=math.cos(math.radians(lat))*math.cos(math.radians(CENTER[0]))*math.sin(math.radians(lon-CENTER[1])/2)**2
    return 6371*2*math.asin(math.sqrt(min(1,a)))


def audit(products,start=START,end=END):
    if start%600 or end%600 or not start<end:
        raise ValueError("UTC window boundaries")
    seen=set()
    duplicate_ids=0
    outside=[]
    offsets=Counter()
    bins=Counter()
    chunks=0
    for chunks_in_product in products.values():
        for a,b,records in chunks_in_product:
            if not all(math.isfinite(x) for x in (a,b)) or b-a!=600:
                raise ValueError("product interval")
            chunks+=1
            offsets[a%600]+=1
            for fid,t,lat,lon in records:
                if type(fid) is not int or not all(math.isfinite(x) for x in (t,lat,lon)) or not -90<=lat<=90 or not -180<=lon<=180:
                    raise ValueError("flash record")
                if not start<=t<end:
                    continue
                if fid in seen:
                    duplicate_ids+=1
                seen.add(fid)
                r=distance(lat,lon)
                for radius in RADII:
                    if r<=radius:
                        bins[int((t-start)//600),radius]+=1
                if not a<=t<b:
                    outside.append((a,b,t,r))
    return {"schema":"sat-dana-li-clock-audit/1","products":len(products),"chunks":chunks,
            "nominal_start_offsets_s":dict(offsets),
            "outside_nominal":len(outside),"before_nominal":sum(t<a for a,b,t,r in outside),
            "after_nominal":sum(t>=b for a,b,t,r in outside),
            "max_early_s":max((a-t for a,b,t,r in outside if t<a),default=0),
            "min_early_s":min((a-t for a,b,t,r in outside if t<a),default=0),
            "outside_by_radius_km":{str(k):sum(r<=k for a,b,t,r in outside) for k in RADII},
            "outside_changes_utc_10min":sum(t//600!=a//600 for a,b,t,r in outside),
            "outside_changes_utc_hour":sum(t//3600!=a//3600 for a,b,t,r in outside),
            "duplicate_ids":duplicate_ids,"unique_ids":len(seen),
            "bins":[{str(r):bins[i,r] for r in RADII} for i in range(int((end-start)//600))],
            "event_clock":"original epoch UTC","product_clock":"nominal start/end retained separately",
            "clock_shift_applied":False,"cause_proven":False,"operational":False}


def replay(path):
    raw=path.read_bytes()
    if len(raw)!=2584974 or sha256(raw).hexdigest()!=PIN:
        raise ValueError("original identity")
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None or len(z.namelist())!=4 or set(z.namelist())!={"observations.json","series.json","metadata.json","fci.json"}:
            raise ValueError("ZIP identity")
        member=z.read("observations.json")
        if sha256(member).hexdigest()!=MEMBER:
            raise ValueError("observation member identity")
        original=json.loads(z.read("series.json"))
        result=audit(json.loads(member))
    if len(original)!=576 or result["duplicate_ids"] or result["chunks"]!=578:
        raise ValueError("archive support")
    for i,r in enumerate(original):
        if r["complete"] is not True or datetime.fromisoformat(r["utc"]).timestamp()!=START+i*600 or r["counts"]!=result["bins"][i]:
            raise ValueError("frozen UTC bin mismatch")
    result["frozen_bins_reproduced"]=576
    result["archive_sha256"]=PIN
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--original",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=replay(a.original)
    with a.out.open("x",encoding="utf-8") as f:json.dump(d,f,sort_keys=True,allow_nan=False,indent=2);f.write("\n")
    print(json.dumps({k:v for k,v in d.items() if k!="bins"},sort_keys=True))
