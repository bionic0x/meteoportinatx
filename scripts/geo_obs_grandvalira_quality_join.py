#!/usr/bin/env python3
"""Private exact 20 m SNW/CLD/SCL/NDSI/DSM join; diagnostics, never truth labels."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

import numpy as np
from geo_obs_ndsi_pilot import (OUTPUT, PRODUCT, BANDS, band_sha, check_contrast,
                                blocks, sha, canonical)
from geo_obs_grandvalira_illumination import EXTENT

DSM_ZIP = "f2de78b0b2fa0f6bb72fb3981be4edf5c78ae352d70108e0b92644c1a69d154b"
DSM_RECEIPT = "cae59fdda5a7f02d7d4f863f7410d21ded7a94a0339e665f3c2f85f34661e9f1"
TILE_SHA = "2e5f7c828f4bcabab39c60df945f7a7725b04d634713f04eecaf1dbed35a2cd6"
MASKS = {"SNW":"MSK_SNWPRB_20m.jp2","CLD":"MSK_CLDPRB_20m.jp2"}
TIME = "2026-12-15T10:59:12.636184Z"


def checked_json(raw, expected):
    if sha(raw)!=expected:
        raise ValueError("externally pinned receipt bytes differ")
    d=json.loads(raw)
    claim=d.pop("sha256_receipt")
    if sha(canonical(d))!=claim:
        raise ValueError("canonical receipt mismatch")
    d["sha256_receipt"]=claim
    return d


def read_mask(path, row):
    import rasterio
    from rasterio.windows import from_bounds
    raw=path.read_bytes()
    if not 0<len(raw)<=8*1024*1024 or len(raw)!=row["bytes"] or sha(raw)!=row["sha256_full_asset"]:
        raise ValueError("original mask bytes mismatch")
    with rasterio.open(path) as ds:
        if ds.crs is None or ds.crs.to_epsg()!=32631 or ds.count!=1 or tuple(ds.res)!=(20,20):
            raise ValueError("native mask support mismatch")
        if ds.transform.a!=20 or ds.transform.e!=-20 or ds.transform.b or ds.transform.d:
            raise ValueError("native orientation")
        w=from_bounds(*EXTENT,ds.transform)
        vals=(w.col_off,w.row_off,w.width,w.height)
        if any(abs(x-round(x))>1e-6 for x in vals):
            raise ValueError("native mask misalignment")
        w=w.round_offsets().round_lengths()
        if w.col_off<0 or w.row_off<0 or w.col_off+w.width>ds.width or w.row_off+w.height>ds.height:
            raise ValueError("outside native mask")
        a=ds.read(1,window=w)
        valid=(ds.read_masks(1,window=w)>0)&(a>=0)&(a<=100)
    if a.shape!=(10,10) or not np.issubdtype(a.dtype,np.integer):
        raise ValueError("invalid native shape or dtype")
    if band_sha(a)!=row["native_int32_le_sha256"] or sha(valid.astype("uint8").tobytes())!=row["valid_uint8_sha256"]:
        raise ValueError("native window or validity hash mismatch")
    return a,valid


def diagnostics(ndsi,scl,snw,cld,vs,vcl,inc,terrain_known):
    arrays=[ndsi,scl,snw,cld,vs,vcl,inc,terrain_known]
    if any(np.shape(a)!=(10,10) for a in arrays):
        raise ValueError("common 20m support required")
    base=np.isfinite(ndsi)&np.isin(scl,(4,5,11))
    joint=base&vs&vcl&terrain_known&np.isfinite(inc)
    if np.any(joint&((snw<0)|(snw>100)|(cld<0)|(cld>100))):
        raise ValueError("invalid mask probability")
    def stat(m):
        n=int(m.sum())
        return {"cells":n,"area_m2":n*400,
                "ndsi_mean":float(ndsi[m].mean()) if n else None,
                "snw_mean_code":float(snw[m].mean()) if n else None,
                "cld_mean_code":float(cld[m].mean()) if n else None,
                "cos_incidence_mean":float(inc[m].mean()) if n else None,
                "scl11":int((m&(scl==11)).sum()),
                "ndsi_ge_0_4":int((m&(ndsi>=.4)).sum()),
                "both":int((m&(scl==11)&(ndsi>=.4)).sum())}
    rows=[]
    # Fixed exploratory code bins; not calibrated cloud/snow thresholds.
    for band,a in (("SNW",snw),("CLD",cld)):
        for lo,hi in ((0,20),(20,80),(80,101)):
            rows.append({"mask":band,"lower_inclusive":lo,"upper_exclusive":hi,
                         **stat(joint&(a>=lo)&(a<hi))})
        if sum(r["cells"] for r in rows if r["mask"]==band)!=int(joint.sum()):
            raise ValueError("mask partition does not close")
    return {"total_cells":100,"base_optical_valid":int(base.sum()),
            "native_snow_valid":int(vs.sum()),"native_cloud_valid":int(vcl.sum()),
            "terrain_known":int(terrain_known.sum()),"joint":stat(joint),
            "excluded_from_joint":100-int(joint.sum()),"fixed_mask_code_bins":rows,
            "by_scl":{str(k):stat(joint&(scl==k)) for k in (4,5,11)}}


def replay(nc,contrast,dsm,quality,quality_sha,folder):
    import h5py
    if nc.stat().st_size!=27554 or sha(nc.read_bytes())!=OUTPUT:
        raise ValueError("not original NetCDF")
    check_contrast(contrast.read_bytes())
    with h5py.File(nc,"r") as f:
        arrays={k:f[k][0] for k in BANDS}
    if any(a.shape!=(20,20) or band_sha(a)!=BANDS[k] for k,a in arrays.items()):
        raise ValueError("original optical band mismatch")
    g=blocks(arrays["B03"]); b=blocks(arrays["B11"]); c=blocks(arrays["SCL"])
    if not np.all(b==b[:,:,:1,:1]) or not np.all(c==c[:,:,:1,:1]):
        raise ValueError("native 20m replication mismatch")
    g=g.astype(float).mean(axis=(2,3));b=b[:,:,0,0].astype(float);scl=c[:,:,0,0]
    ndsi=np.full((10,10),np.nan)
    np.divide(g-b,g+b,out=ndsi,where=(g>=0)&(b>=0)&(g+b>0))
    if sha(dsm.read_bytes())!=DSM_ZIP:
        raise ValueError("wrong DSM archive")
    with zipfile.ZipFile(dsm) as z:
        if z.testzip() is not None or len(z.namelist())!=1:
            raise ValueError("DSM ZIP integrity")
        terrain=json.loads(z.read(z.namelist()[0]))
    h=terrain.pop("sha256_receipt")
    canonical_terrain=json.dumps(terrain,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if h!=DSM_RECEIPT or sha(canonical_terrain)!=h or terrain["extent_m"]!=EXTENT:
        raise ValueError("wrong terrain receipt")
    cells=terrain["cells"]
    if len(cells)!=100 or any((x["row"],x["col"],x["x"],x["y"])!=(i//10,i%10,390850+(i%10)*20,4711650-(i//10)*20) for i,x in enumerate(cells)):
        raise ValueError("terrain not same ordered grid")
    inc=np.array([x["cos_incidence"] if x["cos_incidence"] is not None else np.nan for x in cells]).reshape(10,10)
    known=np.array([x["state_10km"] not in ("UNKNOWN","MARGINAL","NIGHT") for x in cells]).reshape(10,10)
    q=checked_json(quality.read_bytes(),quality_sha)
    if (q["status"]!="PRIVATE_NATIVE_MASKS_VERIFIED" or q["product"]!=PRODUCT
        or q["aoi_epsg32631"]!=EXTENT or q["tile_sensing_time"]!=TIME
        or q["ledger_eligible"] is not False or set(q["assets"])!={"tile_xml","SNW","CLD"}
        or q["assets"]["tile_xml"]["sha256_full_asset"]!=TILE_SHA
        or not all(a["private_readback_verified"] is True for a in q["assets"].values())):
        raise ValueError("native QA evidence incomplete")
    snw,vs=read_mask(folder/MASKS["SNW"],q["assets"]["SNW"])
    cld,vcl=read_mask(folder/MASKS["CLD"],q["assets"]["CLD"])
    return {"schema":"geo-obs-grandvalira-quality-private-join/1","status":"NATIVE_QA_DIAGNOSTIC_ONLY",
            "source_netcdf_sha256":OUTPUT,"source_dsm_zip_sha256":DSM_ZIP,
            "source_quality_receipt_bytes_sha256":quality_sha,"product":PRODUCT,"extent_m":EXTENT,
            "diagnostic":diagnostics(ndsi,scl,snw,cld,vs,vcl,inc,known),
            "ledger_eligible":False,"physical_validation":False,
            "scope":"Single 4ha pilot; related Sen2Cor products, no independent truth or selected threshold."}


def self_test():
    shape=(10,10)
    ndsi=np.full(shape,.5);scl=np.full(shape,11);snw=np.zeros(shape);cld=np.full(shape,80)
    valid=np.ones(shape,dtype=bool);other=valid.copy();other[0,0]=False
    r=diagnostics(ndsi,scl,snw,cld,valid,other,np.full(shape,.5),valid)
    assert r["joint"]["cells"]==99 and r["joint"]["snw_mean_code"]==0 and r["excluded_from_joint"]==1
    assert r["fixed_mask_code_bins"][0]["cells"]==99 and r["fixed_mask_code_bins"][-1]["cells"]==99
    empty=diagnostics(ndsi,scl,snw,cld,valid,~valid,np.full(shape,.5),valid)
    assert empty["joint"]["cells"]==0 and empty["joint"]["ndsi_mean"] is None
    print("Quality join support, exclusion, zero probability and empty denominator PASS")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    for x in ("nc","contrast","dsm","quality","folder","out"):
        p.add_argument("--"+x,type=Path)
    p.add_argument("--quality-sha256")
    a=p.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not all((a.nc,a.contrast,a.dsm,a.quality,a.folder,a.out,a.quality_sha256)):
        p.error("all original private inputs and pinned QA receipt hash required")
    r=replay(a.nc,a.contrast,a.dsm,a.quality,a.quality_sha256,a.folder)
    r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(r,f,indent=2,allow_nan=False)
        f.write("\n")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
