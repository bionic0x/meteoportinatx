#!/usr/bin/env python3
"""Read immutable IFS packing metadata and test a separate saturation sensitivity."""
import argparse
import io
import json
import math
from pathlib import Path
import subprocess
import tempfile
import zipfile

from geo_obs_native_dem_replay import restore_original, native_samples, NODES, node_key
from geo_obs_spatial_operator import canonical, sha
from alp_ifs72_precipitation_partition import bounds
from alp_h10_ifs72_precipitation_snow import simulate

RECEIPT_ARTIFACT=17329932851
RECEIPT_ZIP_SHA="b1bff68cff2032b58aeea100d80eca51b7c9a68e25cb09cf90bcdf65e00490d7"
RECEIPT_SHA="65f5e4c27c6fbc73320bd76b2c33ee3b1661543eaffdb2cb20563fadec841215"
ATM_ARTIFACT=17313614425


def source_receipt(archive=None):
    raw=Path(archive).read_bytes() if archive is not None else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{RECEIPT_ARTIFACT}/zip"],
        check=True,capture_output=True,timeout=60).stdout
    if len(raw)!=187894 or sha(raw)!=RECEIPT_ZIP_SHA:
        raise ValueError("pinned replay ZIP mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:
            raise ValueError("bad replay ZIP")
        d=json.loads(z.read("geo-obs-native-dem-replay.json"))
    h=d.pop("sha256_receipt")
    if h!=RECEIPT_SHA or sha(canonical(d))!=h:
        raise ValueError("pinned replay canonical receipt mismatch")
    if d["schema"]!="geo-obs-native-dem-conditional-replay/0.1" or any(d[k] is not False for k in ("operational","ledger_eligible","physical_validation")):
        raise ValueError("unexpected source scope")
    return d


def feasibility(t,td,et,ed):
    if not all(type(v) in (float,int) and math.isfinite(v) for v in (t,td,et,ed)) or min(et,ed)<0:
        raise ValueError("invalid packing envelope")
    lo=max(t-et,td-ed);hi=min(t+et,td+ed)
    excess=td-t
    if excess<=0:
        return {"status":"RAW_ADMISSIBLE","excess_k":excess,"saturation_witness_k":None}
    result={"excess_k":excess,"combined_packing_error_k":et+ed,
            "minimum_excess_k":td-ed-(t+et),"maximum_excess_k":td+ed-(t-et),
            "saturation_overlap_k":[lo,hi] if lo<=hi else None,
            "saturation_witness_k":None}
    if lo>hi:
        result["status"]="INCOMPATIBLE_WITH_PACKING_ENVELOPE"
        return result
    # Equal-weight minimum squared adjustment, constrained to both error intervals.
    w=max(lo,min(hi,(t+td)/2))
    if abs(w-t)>et+1e-12 or abs(w-td)>ed+1e-12:
        raise ArithmeticError("witness outside envelope")
    result.update(status="PACKING_COMPATIBLE_CONDITIONAL_WITNESS",saturation_witness_k=w,
                  delta_t_k=w-t,delta_td_k=w-td)
    return result


def packing(raw):
    import eccodes as ec
    gid=ec.codes_new_from_message(raw)
    try:
        keys=("packingType","packingError","bitsPerValue","binaryScaleFactor","decimalScaleFactor","referenceValue")
        d={k:ec.codes_get(gid,k) for k in keys}
        if d["packingType"]!="grid_ccsds" or not math.isfinite(d["packingError"]) or d["packingError"]<0:
            raise ValueError("unsupported packing error semantics")
        return d
    finally:
        ec.codes_release(gid)


def rh_water(t,td):
    """Magnus water-reference sensitivity; diagnostic, not model RH."""
    t-=273.15;td-=273.15
    return 100*math.exp(17.67*td/(td+243.5)-17.67*t/(t+243.5))


def audit(archive=None, originals=None):
    d=source_receipt(archive)
    targets=d["provenance"]["target_nodes"]
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        path,restore=restore_original(Path(tmp),"atmosphere",ATM_ARTIFACT,source=originals)
        with zipfile.ZipFile(path) as z:
            for node in NODES:
                src=targets[node_key(node)]
                fields={(v["lead_h"],v["param"]):v for v in src["source_fields"] if v["kind"]=="atmosphere"}
                if len(fields)!=125:raise ValueError("unexpected atmospheric field count")
                atm={int(k):tuple(v) for k,v in src["atmospheric_endpoints"].items() if v is not None}
                sensitivity=dict(atm);decisions=[]
                for rejection in src["atmospheric_rejections"]:
                    h=rejection["lead_h"];meta={}
                    if rejection["reason"]!="TD_ABOVE_T":
                        raise ValueError("unexpected original rejection")
                    for lead in (h-3,h,h+3):
                        for p in ("2t","2d"):
                            raw=z.read(f"step{lead}-{p}.grib2")
                            sample=native_samples(raw,p,lead,"atmosphere")[node]
                            ref=fields[lead,p]
                            if sample["sha256"]!=ref["sha256"] or sample["value"]!=ref["value"]:
                                raise ValueError("fresh target sample differs")
                            meta[lead,p]={"value_k":sample["value"],"source_sha256":sample["sha256"],**packing(raw)}
                    t,td=(meta[h,p]["value_k"] for p in ("2t","2d"))
                    if (t,td)!=(rejection["air_k"],rejection["dewpoint_k"]):
                        raise ValueError("original rejection mismatch")
                    f=feasibility(t,td,meta[h,"2t"]["packingError"],meta[h,"2d"]["packingError"])
                    w=f["saturation_witness_k"]
                    if w is not None:
                        p,u,v=(fields[h,k]["value"] for k in ("sp","10u","10v"))
                        if math.hypot(u,v)>100:raise ValueError("invalid wind")
                        sensitivity[h]=(w-273.15,w-273.15,p/100,u,v)
                    decisions.append({"lead_h":h,"original":rejection,"rh_water_diagnostic_pct":rh_water(t,td),
                        "packing_test":f,"neighbour_metadata":[{"lead_h":lead,"param":p,**m} for (lead,p),m in meta.items()]})
                result=None
                if decisions and len(sensitivity)>len(atm):
                    rad_by={(x["end_lead_h"],x["field"]):x["mean_w_m2"] for x in src["radiation_intervals"]}
                    if len(rad_by)!=48:raise ValueError("incomplete radiation")
                    rad=[(rad_by[h,"ssrd"],rad_by[h,"strd"]) for h in range(3,73,3)]
                    witness=next(w for w in bounds(src["precipitation_cumulative_mm_and_error"])["joint_witnesses"] if w["name"]=="min_snow")
                    original=simulate(rad,atm,witness["intervals"],mode="omit_non_snow",dt=300,swe=100.,t0=-5.)
                    trial=simulate(rad,sensitivity,witness["intervals"],mode="omit_non_snow",dt=300,swe=100.,t0=-5.)
                    old=src["separate_h10_72h_reference"]
                    if any(original[k]!=old[k] for k in ("elapsed_seconds","termination","complete")):
                        raise ValueError("original trajectory no longer reproduces")
                    keys=("complete","termination","elapsed_seconds","mass_residual_kg_m2","energy_residual_j_m2")
                    overlap=original["elapsed_seconds"]
                    matches=[x for x in trial["snapshots"] if x["elapsed_seconds"]==overlap]
                    result={"original":{**{k:original[k] for k in keys},"final":original["snapshots"][-1]},
                            "conditional":{**{k:trial[k] for k in keys},"final":trial["snapshots"][-1]},
                            "matched_original_end_seconds":overlap if matches else None,
                            "conditional_at_original_end":matches[-1] if matches else None,
                            "ledger_eligible":False}
                rows.append({"node_latlon":node,"original_endpoints":len(atm),"conditional_endpoints":len(sensitivity),
                             "rejections":decisions,"sensitivity_replay":result})
    return {"schema":"geo-obs-atmospheric-packing-audit/0.1","source_receipt_sha256":RECEIPT_SHA,
            "atmosphere_archive":restore,"rows":rows,"operational":False,"physical_validation":False,
            "ledger_eligible":False,
            "limitations":["packingError used as conditional independent envelope, not certified bound or probability.",
                           "Compatible witness does not prove packing caused the inversion; unresolved model supersaturation/postprocessing.",
                           "Original rejected endpoints and prior replay remain unchanged. No operational repair.",
                           "Saturation witness is sensitivity only; dewpoint and temperature may both change within their envelopes."]}


def self_test():
    assert feasibility(273.,273.04,.03,.02)["status"]=="PACKING_COMPATIBLE_CONDITIONAL_WITNESS"
    assert feasibility(273.,273.04,.01,.01)["saturation_witness_k"] is None
    assert feasibility(273.,272.,.01,.01)["status"]=="RAW_ADMISSIBLE"
    assert rh_water(273.,273.)==100
    try:feasibility(273.,273.01,-1.,0.)
    except ValueError:pass
    else:raise AssertionError("negative error accepted")


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true")
    p.add_argument("--archive",type=Path);p.add_argument("--originals",type=Path);p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:self_test();return 0
    if a.out is None:p.error("--out required")
    r=audit(a.archive,a.originals);r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,allow_nan=False);f.write("\n")
    for x in r["rows"]:
        print(x["node_latlon"],x["original_endpoints"],x["conditional_endpoints"],
              [v["packing_test"] for v in x["rejections"]],x["sensitivity_replay"])
    return 0


if __name__=="__main__":
    raise SystemExit(main())
