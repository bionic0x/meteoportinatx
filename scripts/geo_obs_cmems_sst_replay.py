#!/usr/bin/env python3
"""Verify frozen Marine L4 subset bytes offline. No credentials, retrieval, or source-byte claim."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from geo_obs_cmems_sst_probe import DAY, VERSION, BOX, SST, ANOM, MAX_FILE, inspect

CATALOGUE_ZIP = "0d8f0e94512216de7c43165b59018b423fe157120be4009b139283101538a868"
CATALOGUE_RECEIPT = "de5ffba5a3e8976cd288456f2f013ffdab5d93b2073a9a92b09f6e641090237e"
STEP = 1/120
# Source metadata version 202611, ARCO coordinate extrema from frozen catalogue artifact.
GRID = {"latitude": (30.254167556762695,45.99583435058594,BOX[1],BOX[3],54),
        "longitude": (-18.120832443237305,36.24583435058594,BOX[0],BOX[2],66)}
ATOL_DEG = 1e-5
EXPECTED = {SST:"sst.nc", ANOM:"anomaly.nc"}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


def expected_axis(axis):
    import numpy as np
    lo,hi,b0,b1,n=GRID[axis]
    a=lo+np.arange(round((hi-lo)/STEP)+1)*STEP
    a=a[(a>=b0)&(a<=b1)]
    if len(a)!=n:
        raise ValueError("frozen grid mismatch")
    return a


def grid_check(dataset):
    import numpy as np
    for axis, spec in GRID.items():
        a=np.asarray(dataset[axis].values,dtype=float)
        if a.ndim!=1 or len(a)!=spec[-1] or not np.isfinite(a).all():
            raise ValueError("incomplete native subset grid")
        if not (np.all(np.diff(a)>0) or np.all(np.diff(a)<0)):
            raise ValueError("nonmonotonic grid")
        if not np.allclose(np.sort(a),expected_axis(axis),rtol=0,atol=ATOL_DEG):
            raise ValueError("different source grid")
    if str(dataset.time.values[0])[:10]!=DAY:
        raise ValueError("wrong nominal day")


def diagnose(sst, anomaly):
    grid_check(sst); grid_check(anomaly)
    if str(sst["mask"].attrs.get("units","1"))!="1":
        raise ValueError("unexpected mask units")
    r=inspect(sst,anomaly)
    if r["grid_shape"]!=[54,66] or r["grid_cells"]!=3564:
        raise ValueError("wrong full grid")
    r["grid_step_degrees"] = STEP
    r["grid_coordinate_tolerance_degrees"] = ATOL_DEG
    r["full_grid_verified"] = True
    r["uncertainty_note"] = "Mean cell analysis_error is not uncertainty of the area mean; spatial correlations unmodeled."
    return r


def same(a,b):
    if isinstance(a,dict):
        return isinstance(b,dict) and set(a)<=set(b) and all(same(v,b[k]) for k,v in a.items())
    if isinstance(a,list):
        return isinstance(b,list) and len(a)==len(b) and all(same(v,w) for v,w in zip(a,b))
    if type(a) is float:
        return type(b) in (float,int) and math.isclose(a,b,abs_tol=1e-8,rel_tol=1e-10)
    return type(a)==type(b) and a==b


def replay(root, expected_sha):
    import xarray as xr
    receipt=root/"receipt.json"
    if receipt.stat().st_size>65536:
        raise ValueError("oversized receipt")
    raw=receipt.read_bytes()
    if sha(raw)!=expected_sha:
        raise ValueError("external receipt byte hash mismatch")
    doc=json.loads(raw)
    h=doc.pop("sha256_receipt",None)
    if h!=sha(canonical(doc)):
        raise ValueError("canonical receipt hash mismatch")
    if (doc.get("schema")!="geo-obs-cmems-sst-diagnostic/0.1" or doc.get("dataset_version")!=VERSION or
        doc.get("day")!=DAY or doc.get("bbox")!=list(BOX) or doc.get("source_catalogue_sha256")!=CATALOGUE_ZIP or
        doc.get("ledger_eligible") is not False or doc.get("gate")!="DIAGNOSTIC_READ"):
        raise ValueError("wrong or incomplete acquisition")
    assets=doc.get("assets",[])
    if len(assets)!=2 or set(x["dataset_id"] for x in assets)!=set(EXPECTED):
        raise ValueError("missing/duplicate marine dataset")
    verified=[]
    for a in assets:
        name=EXPECTED[a["dataset_id"]]
        path=root/name
        if a["filename"]!=name or path.is_symlink() or not 0<path.stat().st_size<=MAX_FILE or path.stat().st_size!=a["bytes"]:
            raise ValueError("subset file identity mismatch")
        if sha(path.read_bytes())!=a["sha256_subset"] or a.get("sha256_source") is not None:
            raise ValueError("subset hash mismatch or unsupported native-file claim")
        verified.append(a)
    with xr.open_dataset(root/"sst.nc") as s,xr.open_dataset(root/"anomaly.nc") as a:
        diagnostic=diagnose(s,a)
    if diagnostic["status"]!="DIAGNOSTIC_READ" or not same(doc["diagnostic"],diagnostic):
        raise ValueError("original diagnostic mismatch")
    return {"schema":"geo-obs-cmems-sst-replay/0.1","status":"PINNED_SUBSET_REPLAY_ONLY",
            "ledger_eligible":False,"physical_validation":False,"license_review":"pending",
            "source_receipt_bytes_sha256":expected_sha,"source_receipt_canonical_sha256":h,
            "source_catalogue_zip_sha256":CATALOGUE_ZIP,"source_catalogue_receipt_sha256":CATALOGUE_RECEIPT,
            "dataset_version":VERSION,"day":DAY,"bbox":BOX,"assets":verified,"diagnostic":diagnostic,
            "scope":"Daily L4 foundation SST, not instantaneous/in-situ temperature; subset hashes not native source hashes."}


def self_test():
    import numpy as np
    import xarray as xr
    shape=(1,54,66)
    coords={"time":[np.datetime64(DAY)],"latitude":expected_axis("latitude"),"longitude":expected_axis("longitude")}
    dims=("time","latitude","longitude")
    m=np.ones(shape);m[0,0,0]=2
    s=xr.Dataset({"analysed_sst":(dims,np.full(shape,290.),{"units":"kelvin"}),
                  "analysis_error":(dims,np.full(shape,.5),{"units":"kelvin"}),
                  "mask":(dims,m,{"units":"1"})},coords=coords)
    a=xr.Dataset({"sst_anomaly":(dims,np.ones(shape),{"units":"Celsius"})},coords=coords)
    r=diagnose(s,a)
    assert r["grid_cells"]==3564 and r["sst_valid_cells"]==3563 and math.isclose(r["sst_mean_c"],16.85)
    for bad in (s.isel(longitude=slice(1,None)), s.assign_coords(latitude=s.latitude+.001)):
        try:
            diagnose(bad,a)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid native grid admitted")
    assert diagnose(s.assign(mask=s["mask"]*0),a)["status"]=="NO_JOINT_VALID_DATA"
    # Entire disk fixture is synthetic; verify byte and canonical receipt gates too.
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        s.to_netcdf(root/"sst.nc",engine="scipy")
        a.to_netcdf(root/"anomaly.nc",engine="scipy")
        assets=[]
        for dataset,name in EXPECTED.items():
            raw=(root/name).read_bytes()
            assets.append({"dataset_id":dataset,"filename":name,"bytes":len(raw),
                           "sha256_subset":sha(raw),"sha256_source":None})
        with xr.open_dataset(root/"sst.nc") as sr,xr.open_dataset(root/"anomaly.nc") as ar:
            d=inspect(sr,ar)
        rec={"schema":"geo-obs-cmems-sst-diagnostic/0.1","dataset_version":VERSION,
             "day":DAY,"bbox":BOX,"source_catalogue_sha256":CATALOGUE_ZIP,
             "ledger_eligible":False,"gate":"DIAGNOSTIC_READ","assets":assets,"diagnostic":d}
        rec["sha256_receipt"]=sha(canonical(rec))
        raw=canonical(rec)
        (root/"receipt.json").write_bytes(raw)
        assert replay(root,sha(raw))["diagnostic"]["grid_cells"]==3564
        with (root/"sst.nc").open("ab") as out:
            out.write(b"tamper")
        try:
            replay(root,sha(raw))
        except ValueError:
            pass
        else:
            raise AssertionError("altered subset accepted")
    print("Marine 1/120-degree complete grid, mask, units, byte replay and tamper gates PASS")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--root",type=Path)
    p.add_argument("--receipt-sha256")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not all((a.root,a.receipt_sha256,a.out)):
        p.error("private original root, externally pinned receipt SHA-256 and new output required")
    result=replay(a.root,a.receipt_sha256)
    result["sha256_receipt"]=sha(canonical(result))
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
