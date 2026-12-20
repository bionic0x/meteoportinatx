#!/usr/bin/env python3
"""Private shadow marine context and frozen MEDSEA profile contract. No provider requests."""
import argparse
import datetime as dt
import io
import json
import math
import subprocess
import zipfile
from pathlib import Path
import numpy as np
from geo_obs_cmems_sst_replay import replay, canonical, sha
from geo_obs_cmems_sst_probe import BOX
from geo_obs_marine_phy_wav_probe import inspect as inspect_surface

ART=17314376413
ZIP="0d8f0e94512216de7c43165b59018b423fe157120be4009b139283101538a868"
RECEIPT="de5ffba5a3e8976cd288456f2f013ffdab5d93b2073a9a92b09f6e641090237e"
PHY="MEDSEA_ANALYSISFORECAST_PHY_006_013"
META="cb070545c297caefcee592b3b2f59960e18b302b4a5cdb777aa4c1963ac656a7"
CURRENT="cmems_mod_med_phy-cur_anfc_4.2km-2D_PT1H-m"
PROFILE="cmems_mod_med_phy-tem_anfc_4.2km_P1D-m"
START="2026-12-18T00:00:00Z"
END="2026-12-20T23:59:59Z"
MAX_DEPTH=100.
ATOL=1e-5

def one(seq):
    if len(seq)!=1:
        raise ValueError("ambiguous catalogue identity")
    return seq[0]

def axis(c,lo,hi):
    n=round((c["maximum_value"]-c["minimum_value"])/c["step"])+1
    v=np.linspace(c["minimum_value"],c["maximum_value"],n)
    return v[(v>=lo)&(v<=hi)].tolist()

def contract(raw):
    if len(raw)!=22715 or sha(raw)!=ZIP:
        raise ValueError("wrong original catalogue bytes")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):
            raise ValueError("invalid original ZIP")
        rec=json.loads(z.read("receipt.json"))
        if rec.pop("sha256_receipt")!=RECEIPT or sha(canonical(rec))!=RECEIPT:
            raise ValueError("wrong canonical catalogue")
        metadata=z.read(PHY+".json")
        if sha(metadata)!=META:
            raise ValueError("wrong original PHY metadata")
    product=one([p for p in json.loads(metadata)["products"] if p["product_id"]==PHY])
    result={"schema":"geo-obs59-medsea-contract/1","source_zip":ZIP,"source_receipt":RECEIPT,"source_metadata":META,"start":START,"end":END,"bbox":BOX,"streams":{},"field_acquisition":False,"physical_validation":False,"ledger_eligible":False,"operational":False}
    for key,name,version,variables,step in (("current",CURRENT,"202611",["uo","vo"],3600000),("profile",PROFILE,"202511",["thetao"],86400000)):
        ds=one([d for d in product["datasets"] if d["dataset_id"]==name])
        v=one([v for v in ds["versions"] if v["label"]==version])
        part=one([p for p in v["parts"] if p["name"]=="default"])
        service=one([s for s in part["services"] if s["service_name"]=="arco-geo-series"])
        found=[one([v for v in service["variables"] if v["short_name"]==name]) for name in variables]
        units={v["short_name"]:v["units"] for v in found}
        assert units==({"uo":"m s-1","vo":"m s-1"} if key=="current" else {"thetao":"degrees_C"})
        coords={c["coordinate_id"]:c for c in found[0]["coordinates"]}
        for var in found[1:]:
            assert var["coordinates"]==found[0]["coordinates"]
        assert coords["time"]["step"]==step
        start=dt.datetime.fromisoformat(START.replace("Z","+00:00")).timestamp()*1000
        end=dt.datetime.fromisoformat(END.replace("Z","+00:00")).timestamp()*1000
        assert coords["time"]["minimum_value"]<=start<=end<=coords["time"]["maximum_value"]
        lat=axis(coords["latitude"],BOX[1],BOX[3])
        lon=axis(coords["longitude"],BOX[0],BOX[2])
        assert (len(lat),len(lon))==(11,14)
        depth=sorted(d for d in coords.get("depth",{}).get("values",[]) if 0<=d<=MAX_DEPTH)
        if key=="profile":
            assert len(depth)==24 and len(coords["depth"]["values"])==141 and coords["depth"]["coordinate_unit"]=="m"
        else:
            assert not depth
        result["streams"][key]={"dataset":name,"version":version,"part":"default","variables":variables,"units":units,"latitude":lat,"longitude":lon,"depth_m":depth,"time_step_ms":step,"samples":72 if key=="current" else 3,"grid_cells":154,"expected_scalar_cells":154*(72*2 if key=="current" else 3*24)}
    return result

def verify_axis(ds,name,expected):
    a=np.asarray(ds[name].values,dtype=float)
    if ds[name].dims!=(name,) or a.ndim!=1 or len(a)!=len(expected) or not np.isfinite(a).all() or not (np.all(np.diff(a)>0) or np.all(np.diff(a)<0)) or not np.allclose(np.sort(a),expected,rtol=0,atol=ATOL):
        raise ValueError("different native "+name)

def current(ds,spec):
    for axis_name in ("latitude","longitude"):
        verify_axis(ds,axis_name,spec[axis_name])
    r=inspect_surface(ds,("uo","vo"),dt.datetime.fromisoformat(START.replace("Z","+00:00")))
    # Joint vector support; speed of mean vector is not mean of speed.
    u=r["fields"]["uo"]["series"];v=r["fields"]["vo"]["series"]
    r["mean_vector_speed_m_s"]=[math.hypot(a["value"],b["value"]) if a["value"] is not None and b["value"] is not None else None for a,b in zip(u,v)]
    return r

def profile(ds,spec):
    dims=("time","depth","latitude","longitude")
    for n in ("latitude","longitude","depth"):
        verify_axis(ds,n,spec["depth_m"] if n=="depth" else spec[n])
    if ds["depth"].attrs.get("units")!="m" or ds["depth"].attrs.get("positive") not in (None,"down"):
        raise ValueError("unexpected depth semantics")
    t=np.asarray(ds.time.values)
    if ds.time.dims!=("time",) or t.dtype.kind!="M" or t.size!=3 or np.isnat(t).any():
        raise ValueError("wrong daily support")
    if not np.all(np.diff(t)==np.timedelta64(1,"D")) or not np.array_equal(t.astype("datetime64[D]"),np.arange(np.datetime64("2026-12-18"),np.datetime64("2026-12-21"))):
        raise ValueError("wrong dates")
    if set(ds.thetao.dims)!=set(dims) or ds.thetao.attrs.get("units","").lower()!="degrees_c":
        raise ValueError("unexpected temperature schema")
    ordered=ds.sortby("depth")
    a=ordered.thetao.transpose(*dims).values.astype(float)
    eligible=np.isfinite(a)&(a>=-3)&(a<=40)
    # Strict common full-depth AND full-time support; no infilling or extrapolation.
    fixed=eligible.all(axis=(0,1))
    w=np.broadcast_to(np.cos(np.deg2rad(ordered.latitude.values))[:,None],fixed.shape)
    rows=[]
    for i,day in enumerate(t):
        values=[float(np.average(a[i,j][fixed],weights=w[fixed])) if fixed.any() else None for j in range(len(spec["depth_m"]))]
        rows.append({"valid_time":str(day),"potential_temperature_c":values,"finite_cells_by_depth":eligible[i].sum(axis=(1,2)).tolist()})
    return {"status":"DIAGNOSTIC_READ" if fixed.any() else "UNKNOWN","depth_m":spec["depth_m"],"grid_cells":int(fixed.size),"common_full_depth_time_cells":int(fixed.sum()),"fixed_cell_indices_yx":np.argwhere(fixed).tolist(),"series":rows,"mask_status":"FINITE_MODEL_SUPPORT_NOT_VERIFIED_WET_MASK","forecast_initialization_utc":None,"forecast_class":"ANALYSIS_OR_FORECAST_UNRESOLVED","heat_content_j_m2":None,"heat_content_reason":"NO_NATIVE_LAYER_INTERFACES_OR_DENSITY","physical_validation":False,"ledger_eligible":False}

def temporal_metadata(sst, anomaly, nominal, as_of):
    """Conservative provenance check, not a proof of provider publication time."""
    def stamp(v):
        return dt.datetime.strptime(v, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
    def split_stamp(date, time):
        return dt.datetime.fromisoformat(date+"T"+time+"+00:00")
    try:
        intervals=[
            (stamp(sst["time_coverage_start"]), stamp(sst["time_coverage_end"]), stamp(sst["date_created"])),
            (split_stamp(anomaly["start_date"],anomaly["start_time"]),
             split_stamp(anomaly["stop_date"],anomaly["stop_time"]),stamp(anomaly["date_created"])),
        ]
        if (stamp(sst["start_time"]),stamp(sst["stop_time"]))!=intervals[0][:2]:
            return "GLOBAL_ATTRIBUTES_INCONSISTENT"
        for start,end,created in intervals:
            if not start<=nominal<=end<=created<=as_of or end-start>dt.timedelta(days=1):
                return "GLOBAL_ATTRIBUTES_DISAGREE_WITH_DECODED_TIME_COORDINATE"
    except (KeyError,ValueError,TypeError):
        return "TEMPORAL_METADATA_UNKNOWN"
    return "GLOBAL_ATTRIBUTES_CONSISTENT_NOT_PUBLICATION_VERIFIED"


# Exact supplemental offline replay of the original daily files; not a generic
# waiver for bad ARCO attributes. Verified again on 2026-12-20 15:33:06 UTC.
NATIVE_PARITY_BYTES="c426e66e5ec439b9e9f1d8b0ee4078decf9c461801dc1a53305e5f9022f5d7a8"
NATIVE_PARITY_CANON="1c3e08e0a10f9660d9f8942837e0f05022bdb84805c90f0ec9ae3b5d06f032f1"
NATIVE_PARITY_ARCO="7a12697e8bca1a9fd57a643b705aef555dcb134fa007847e174d291c984dc344"
NATIVE_PARITY_RECHECK=dt.datetime(2026,12,20,15,33,6,tzinfo=dt.timezone.utc)

def pinned_native_parity(raw,receipt_sha,nominal,as_of):
    if (receipt_sha!=NATIVE_PARITY_ARCO or nominal!=dt.datetime(2026,12,18,tzinfo=dt.timezone.utc)
        or as_of<NATIVE_PARITY_RECHECK or len(raw)!=3347 or sha(raw)!=NATIVE_PARITY_BYTES):
        return False
    try:
        d=json.loads(raw)
        if d.pop("sha256_receipt")!=NATIVE_PARITY_CANON or sha(canonical(d))!=NATIVE_PARITY_CANON:
            return False
        if (d["schema"]!="geo-obs63-native-replay/1" or d["status"]!="NATIVE_TEMPORAL_PARITY_VERIFIED"
            or d["original_arco_receipt_sha256"]!=receipt_sha or d["original_run"]!=50640373046
            or d["original_conclusion"]!="failure" or d["original_run_reclassified"] is not False
            or any(d[k] is not False for k in ("physical_validation","publication_time_verified","ledger_eligible","operational","public_redistribution"))):
            return False
        expected={"sst.nc":{"analysed_sst","analysis_error","mask"},"anomaly.nc":{"sst_anomaly"}}
        if set(d["streams"])!=set(expected):return False
        for name,fields in expected.items():
            a=d["streams"][name]
            if (not a["all_match"] or a["native_temporal"]["coherent"] is not True
                or a["max_axis_delta_deg"]!=[0.,0.] or set(a["fields"])!=fields
                or a["native"]["readback_verified"] is not True
                or dt.datetime.fromisoformat(a["nominal_time"])!=nominal):
                return False
            for v in a["fields"].values():
                if (v["match"] is not True or v["cells"]!=3564 or v["raw_equal_cells"]!=3564
                    or v["validity_mismatch"]!=0 or v["different_cells"]!=0 or v["max_abs_difference"]!=0.):
                    return False
        return True
    except (KeyError,ValueError,TypeError):
        return False

def context(root,receipt_sha,as_of,native_parity=None):
    # Actual values enter the private shadow only via exact original replay.
    now=dt.datetime.fromisoformat(as_of.replace("Z","+00:00"))
    if now.utcoffset()!=dt.timedelta(0):
        raise ValueError("explicit UTC required")
    r=replay(root,receipt_sha)
    t=dt.datetime.fromisoformat(r["diagnostic"]["nominal_time"].replace("Z","+00:00"))
    if t.tzinfo is None:t=t.replace(tzinfo=dt.timezone.utc)
    age=(now-t).total_seconds()/3600
    if age<0:raise ValueError("future observation")
    d=r["diagnostic"]
    # Research policy: 72h from nominal analysis time; not a provider SLA or
    # prospective forecast proof. Historic receipts are retained; stale values null.
    import xarray as xr
    with xr.open_dataset(root/"sst.nc") as a,xr.open_dataset(root/"anomaly.nc") as b:
        temporal=temporal_metadata(a.attrs,b.attrs,t,now)
    coherent=temporal=="GLOBAL_ATTRIBUTES_CONSISTENT_NOT_PUBLICATION_VERIFIED"
    parity=False
    if not coherent and native_parity is not None:
        # External private proof, never fetched or trusted by filename alone.
        if native_parity.is_file() and not native_parity.is_symlink() and native_parity.stat().st_size==3347:
            parity=pinned_native_parity(native_parity.read_bytes(),receipt_sha,t,now)
    coherent=coherent or parity
    fresh=age<=72 and coherent
    status="HOLD_TEMPORAL_PROVENANCE" if not coherent else ("PRIVATE_SHADOW_CONTEXT" if fresh else "STALE")
    return {"schema":"geo-obs59-marine-context/1","status":status,"temporal_metadata_status":temporal,"native_parity_receipt_sha256":NATIVE_PARITY_CANON if parity else None,"temporal_provenance_basis":"PINNED_NATIVE_PARITY_CAPTURE_ONLY" if parity else temporal,"native_parity_recheck_utc":NATIVE_PARITY_RECHECK.isoformat() if parity else None,"publication_time_verified":False,"as_of_utc":as_of,"nominal_time":d["nominal_time"],"age_hours":age,"freshness_limit_hours":72,"freshness_basis":"NOMINAL_ANALYSIS_TIME_NOT_PUBLICATION_TIME","sst_c":d["sst_mean_c"] if fresh else None,"sst_anomaly_k":d["sst_anomaly_mean_k"] if fresh else None,"mean_cell_analysis_error_k":d["mean_analysis_error_k"] if fresh else None,"area_mean_uncertainty_k":None,"native_grid_cells":d["grid_cells"],"valid_cells":d["sst_valid_cells"],"joint_cells":d["sst_anomaly_joint_valid_cells"],"source_receipt_sha256":receipt_sha,"publication":"NONE","operational":False,"physical_validation":False,"ledger_eligible":False,"forecast_weight_change":False,"portus_reactivated":False}

def selftest(spec):
    import xarray as xr
    p=spec["streams"]["profile"]
    times=np.arange(np.datetime64("2026-12-18"),np.datetime64("2026-12-21"))
    shape=(3,24,11,14)
    a=np.full(shape,17.)
    a[0,-1,0,0]=np.nan
    ds=xr.Dataset({"thetao":(("time","depth","latitude","longitude"),a,{"units":"degrees_C"})},coords={"time":times,"depth":("depth",p["depth_m"],{"units":"m","positive":"down"}),"latitude":p["latitude"],"longitude":p["longitude"]})
    r=profile(ds,p)
    assert r["common_full_depth_time_cells"]==153 and np.allclose(r["series"][0]["potential_temperature_c"],[17.]*24,rtol=0,atol=1e-12) and r["heat_content_j_m2"] is None
    assert profile(ds.assign(thetao=ds.thetao.copy(data=np.full(shape,np.nan))),p)["status"]=="UNKNOWN"
    for bad in (ds.isel(depth=slice(1,None)),ds.assign_coords(depth=ds.depth+0.1)):
        try:profile(bad,p)
        except ValueError:pass
        else:raise AssertionError("incorrect depth support admitted")
    c=spec["streams"]["current"]
    times=np.datetime64("2026-12-18T00")+np.arange(72).astype("timedelta64[h]")
    a=np.zeros((72,11,14))
    ds=xr.Dataset({"uo":(("time","latitude","longitude"),a,{"units":"m s-1"}),"vo":(("time","latitude","longitude"),a,{"units":"m s-1"})},coords={"time":times,"latitude":c["latitude"],"longitude":c["longitude"]})
    assert current(ds,c)["mean_vector_speed_m_s"]==[0.]*72
    nominal=dt.datetime(2026,12,18,tzinfo=dt.timezone.utc)
    now=nominal+dt.timedelta(days=2)
    sst={"time_coverage_start":"20261217T190000Z","time_coverage_end":"20261218T070000Z","start_time":"20261217T190000Z","stop_time":"20261218T070000Z","date_created":"20261218T125626Z"}
    an={"start_date":"2026-12-17","start_time":"21:00:00","stop_date":"2026-12-18","stop_time":"06:00:00","date_created":"20261218T125731Z"}
    assert temporal_metadata(sst,an,nominal,now)=="GLOBAL_ATTRIBUTES_CONSISTENT_NOT_PUBLICATION_VERIFIED"
    stale_sst={k:v.replace("202612","202611") for k,v in sst.items()}
    stale_an={k:v.replace("2026-12","2026-11").replace("202612","202611") for k,v in an.items()}
    assert temporal_metadata(stale_sst,stale_an,nominal,now)=="GLOBAL_ATTRIBUTES_DISAGREE_WITH_DECODED_TIME_COORDINATE"
    assert temporal_metadata({},an,nominal,now)=="TEMPORAL_METADATA_UNKNOWN"
    assert not pinned_native_parity(b"{}",NATIVE_PARITY_ARCO,nominal,NATIVE_PARITY_RECHECK)
    assert not pinned_native_parity(b"x"*3347,NATIVE_PARITY_ARCO,nominal,NATIVE_PARITY_RECHECK)
    assert not pinned_native_parity(b"x"*3347,"0"*64,nominal,NATIVE_PARITY_RECHECK)
    assert not pinned_native_parity(b"x"*3347,NATIVE_PARITY_ARCO,nominal,NATIVE_PARITY_RECHECK-dt.timedelta(seconds=1))
    print("PASS frozen catalogue, synthetic fields and fail-closed native parity input; no real marine field read")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--catalogue-zip",type=Path)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--private-root",type=Path)
    p.add_argument("--receipt-sha256")
    p.add_argument("--as-of")
    p.add_argument("--native-parity",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.private_root:
        if not a.receipt_sha256 or not a.as_of or a.self_test:p.error("private replay SHA and UTC as-of required")
        d=context(a.private_root,a.receipt_sha256,a.as_of,a.native_parity)
    else:
        raw=a.catalogue_zip.read_bytes() if a.catalogue_zip else subprocess.check_output(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],timeout=30)
        d=contract(raw)
        if a.self_test:selftest(d)
    d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("xb") as f:f.write(canonical(d))
