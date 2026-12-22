"""ALICE-07 supplementary public recovery; exact missing depths and two failed epochs."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qsl,urlsplit,urlunsplit,urlencode
import time

import hydro_alice_expanded as src

MASK_HEX="ffffff40fe80fe01fe00e000e0000000000000000000000000000000"
MASK_SHA="290d07d92ce2a3c70c034b1a63af0e9de3b978a126aeefa422749f5274f0f6eb"
ORIGINAL_SHA="083de16e629677d5dc93e8b43c064dbf842415f8d8a16c33f9990008d16dd460"
D=((15,30),(30,60),(60,100),(100,200))
TILES=((370750,4327250,372125,4328875),(372125,4327250,373500,4328875),
       (370750,4328875,372125,4330500),(372125,4328875,373500,4330500))
SIZE=(1375,1625)


def witness_mask():
    mask=tuple((b>>j)&1 for b in bytes.fromhex(MASK_HEX) for j in range(7,-1,-1))
    if len(mask)!=224 or sum(mask)!=54 or src.SHA(bytes(mask))!=MASK_SHA:
        raise ValueError("fixed research mask identity")
    return mask


def classify(values,explicit_missing):
    """Retain raw source; exclude only on frozen candidate mask, never promote to provider mask."""
    mask=witness_mask()
    rows=list(zip(values,explicit_missing,mask,strict=True))
    for value,missing,excluded in rows:
        if (missing or value==-32768) and not excluded:
            raise ValueError("missing on candidate land")
        if value!=-32768 and not missing and not 0<=value<=1000:
            raise ValueError("unexpected physical range")
    admitted=[v for v,m,x in rows if not x and not m]
    if len(admitted)!=170:
        raise ValueError("candidate support changed")
    return {"candidate_cells":len(admitted),"excluded_cells":54,
            "sentinel_count":sum(v==-32768 for v,_,_ in rows),
            "candidate_median_raw":sorted(admitted)[84:86],
            "provider_mask_certified":False,"candidate_mask_sha256":MASK_SHA}


def soil(out,report):
    import numpy as np
    from rasterio.io import MemoryFile
    def save(name,url):
        if report["requests"]>=9:raise ValueError("request cap")
        report["requests"]+=1
        raw=src.native.get(url)
        (out/name).write_bytes(raw)
        time.sleep(1)
        return raw
    cap=save("capabilities.xml",src.soil_url("wv0010","GetCapabilities"))
    if not {f"wv0010_{a}-{b}cm_mean" for a,b in D}<=src.native.metadata_ids(cap):
        raise ValueError("missing inventory")
    for d in D:
        cov=f"wv0010_{d[0]}-{d[1]}cm_mean"
        desc=save(cov+".xml",src.soil_url("wv0010","DescribeCoverage",d))
        uom=src.native.validate_description(desc,cov)
        raw=save(cov+".response.bin",src.soil_url("wv0010","GetCoverage",d))
        with MemoryFile(raw) as mem,mem.open() as ds:
            if ds.driver!="GTiff" or ds.count!=1 or ds.shape!=(14,16) or not ds.crs or not src.native.equivalent_igh(ds.crs):
                raise ValueError("identity")
            if tuple(ds.bounds)!=src.IGH_BOUNDS or ds.transform.a!=250 or ds.transform.e!=-250 or ds.transform.b or ds.transform.d:
                raise ValueError("exact grid required")
            v=ds.read(1,masked=True)
            if not np.issubdtype(v.dtype,np.integer):
                raise ValueError("unexpected sample encoding")
            q=classify(np.asarray(v.data).ravel().tolist(),np.ma.getmaskarray(v).ravel().tolist())
            q.update(coverage=cov,sha256=src.SHA(raw),metadata_sha256=src.SHA(desc),metadata_uom=uom,bytes=len(raw),provider_nodata=ds.nodata)
        report["layers"].append(q)
        (out/(cov+".response.bin")).rename(out/(cov+".tif"))
    report["state"]="FOUR_MISSING_DEPTHS_RECEIVED_RESEARCH_MASK_ONLY"


def tile_url(year,tile):
    if year not in ("1956","1984") or tile not in TILES:
        raise ValueError("scope")
    u=urlsplit(src.ortho_url(year))
    p=dict(parse_qsl(u.query));p["bbox"]=",".join(map(str,tile));p["size"]="1375,1625"
    return urlunsplit((u.scheme,u.netloc,u.path,urlencode(p),""))


def ortho(year,out,report):
    import numpy as np
    from rasterio.io import MemoryFile
    for i,tile in enumerate(TILES):
        report["requests"]+=1
        meta=src.ideib_get(tile_url(year,tile))
        (out/f"tile{i}.json").write_bytes(meta)
        v=json.loads(meta);e=v["extent"]
        if (v["width"],v["height"])!=SIZE or any(abs(e[k]-x)>1e-6 for k,x in zip(("xmin","ymin","xmax","ymax"),tile)) or e["spatialReference"]["wkid"]!=25831:
            raise ValueError("wrong tile")
        if src.SERVICES[year].replace("/","_") not in urlsplit(v["href"]).path:
            raise ValueError("wrong export identity")
        report["requests"]+=1
        raw=src.ideib_get(v["href"],True)
        (out/f"tile{i}.png").write_bytes(raw)
        with MemoryFile(raw) as mem,mem.open() as ds:
            if ds.driver!="PNG" or (ds.width,ds.height)!=SIZE or ds.count not in (1,2,3,4):
                raise ValueError("invalid tile")
            mask=ds.dataset_mask()>0
            if not mask.any() or np.ptp(ds.read(1)[mask])==0:
                raise ValueError("empty tile")
            report["layers"].append({"tile":i,"bounds":tile,"shape":list(ds.shape),"sha256":src.SHA(raw),"metadata_sha256":src.SHA(meta),"bytes":len(raw),"nontransparent_fraction":float(mask.mean())})
        time.sleep(1)
    report["state"]="FOUR_DERIVED_TILES_RECEIVED_DATE_UNVERIFIED"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target",required=True,choices=["wv0010","1956","1984"])
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--execute",action="store_true")
    a=p.parse_args()
    if not a.execute:
        print(json.dumps({"state":"PLAN_ONLY","target":a.target,"requests_max":9 if a.target=="wv0010" else 8}))
        return 0
    a.out.mkdir(parents=True,exist_ok=False)
    report={"schema":"alice07-supplement/1","target":a.target,"state":"UNKNOWN","requests":0,"layers":[],"operational":False,"physical_validation":False,"ledger_eligible":False,"prior_artifact":17546321907 if a.target=="wv0010" else (17546666798 if a.target=="1956" else 17544989710),"candidate_mask_origin_sha256":ORIGINAL_SHA if a.target=="wv0010" else None}
    try:
        if a.target=="wv0010":soil(a.out,report)
        else:ortho(a.target,a.out,report)
    except Exception as exc:
        report["error_type"]=type(exc).__name__
    (a.out/"receipt.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(report["state"],report["requests"],len(report["layers"]))
    return int(report["state"]=="UNKNOWN")


if __name__=="__main__":raise SystemExit(main())
