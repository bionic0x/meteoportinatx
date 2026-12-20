"""Offline AROME mass replay and conditional packing/SLR shadow, not operations."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path

from arome_native_snow_series import CYCLE, MAX_LEAD, POINTS, FIRST_SHA, decode, reconstruct, finite

ARTIFACT=17370727005
ARTIFACT_SHA="af550f3974d07281acee1e611ea582417fc6e77c5e9e99582836b47a2acb908a"
RATIOS=(5,10,15,20)
EXPECTED_BYTES=1182217591


def packing_error(raw):
    import eccodes as e
    cursor=0
    matches=[]
    while cursor<len(raw):
        n=int.from_bytes(raw[cursor+8:cursor+16],"big")
        if n<20 or cursor+n>len(raw):
            raise ValueError("invalid GRIB length")
        gid=e.codes_new_from_message(raw[cursor:cursor+n])
        cursor+=n
        try:
            if e.codes_get(gid,"shortName")!="tsnowp":
                continue
            keys=("packingType","bitsPerValue","binaryScaleFactor","decimalScaleFactor","packingError")
            info={k:e.codes_get(gid,k) if e.codes_is_defined(gid,k) else None for k in keys}
            if not finite(info["packingError"]) or info["packingError"]<0:
                info["packingError"]=None
            matches.append(info)
        finally:
            e.codes_release(gid)
    if len(matches)!=1:
        raise ValueError("missing or duplicate snow packing metadata")
    return matches[0]


def feasible_bounds(masses,errors):
    """Conditional cumulative envelopes; no selected corrected trajectory.

    Tighten lower bounds forward and upper bounds backward under monotonicity.
    Individual interval extrema are marginal, not a simultaneous realization.
    """
    if len(masses)!=MAX_LEAD or len(errors)!=MAX_LEAD:
        return {"state":"UNKNOWN","reason":"INCOMPLETE_SUPPORT"}
    if any(not finite(v) or v<0 for v in [*masses,*errors]):
        return {"state":"UNKNOWN","reason":"INVALID_OR_MISSING_PACKING_ERROR"}
    lo=[0.]+[max(0.,v-e) for v,e in zip(masses,errors)]
    hi=[0.]+[v+e for v,e in zip(masses,errors)]
    for i in range(1,len(lo)):
        lo[i]=max(lo[i],lo[i-1])
    for i in range(len(hi)-2,-1,-1):
        hi[i]=min(hi[i],hi[i+1])
    bad=[i for i in range(len(lo)) if lo[i]>hi[i]]
    if bad:
        return {"state":"INFEASIBLE_WITHIN_PACKING_BOUNDS","conflicting_endpoints":bad,
                "total_kg_m2":None}
    return {"state":"CONDITIONALLY_FEASIBLE","total_kg_m2":[lo[-1],hi[-1]],
            "interval_bounds_kg_m2":[[max(0.,lo[i]-hi[i-1]),hi[i]-lo[i-1]] for i in range(1,len(lo))],
            "note":"Conditional on ecCodes packingError bounds; no selected trajectory or observed skill."}


def depth_scenarios(mass):
    if not finite(mass) or mass<0:
        return None
    return {str(r):{"depth_cm":mass*r/10,"density_kg_m3":1000/r} for r in RATIOS}


def depth_shadow(reconstructed):
    out={}
    for name,row in reconstructed.items():
        out[name]={"native_mass_kg_m2":row["total_0_51_kg_m2"],
                   "valid_hours":row["valid_hours"],"expected_hours":MAX_LEAD,
                   "total_scenarios":depth_scenarios(row["total_0_51_kg_m2"]) if row["conservation_verified"] else None,
                   "intervals":[{"lead":v["lead"],"start_utc":v["start_utc"],"end_utc":v["end_utc"],
                                 "native_mass_kg_m2":v["kg_m2"],
                                 "scenarios":depth_scenarios(v["kg_m2"]) if v["state"]=="VERIFIED" else None}
                                for v in row["intervals"]],
                   "adaptive_slr":None,"adaptive_reason":"NO_VERIFIED_SAME_CYCLE_TEMPERATURE_PROFILE",
                   "operational":False}
    return out


def replay(folder):
    receipt_bytes=(folder/"capture-receipt.json").read_bytes()
    records=json.loads(receipt_bytes)
    original=json.loads((folder/"report.json").read_bytes())
    if (original["cycle"]!=CYCLE or original["operational"] is not False
            or original["verified_endpoints"]!=MAX_LEAD or original["received_bytes"]!=EXPECTED_BYTES
            or len(records)!=MAX_LEAD or [r["lead"] for r in records]!=list(range(1,MAX_LEAD+1))):
        raise ValueError("unexpected archive receipt")
    expected={f"SP2-{i:02d}.grib2" for i in range(1,MAX_LEAD+1)}|{"report.json","capture-receipt.json"}
    if {p.name for p in folder.iterdir()}!=expected:
        raise ValueError("archive roster differs")
    replayed=[]; packing=[]; received=0
    for row in records:
        i=row["lead"]; raw=(folder/f"SP2-{i:02d}.grib2").read_bytes()
        digest=sha256(raw).hexdigest()
        if row["state"]!="VERIFIED" or len(raw)!=row["bytes"] or digest!=row["sha256"] or (i==1 and digest!=FIRST_SHA):
            raise ValueError("original GRIB bytes mismatch")
        fresh=decode(raw,i)
        if any(fresh[k]!=row[k] for k in fresh):
            raise ValueError("fresh decode differs from original receipt")
        received+=len(raw);replayed.append({"lead":i,"state":"VERIFIED",**fresh})
        packing.append({"lead":i,"source_sha256":digest,**packing_error(raw)})
    if received!=EXPECTED_BYTES:
        raise ValueError("archive byte total mismatch")
    mass=reconstruct(replayed)
    if mass!=original["points"]:
        raise ValueError("mass reconstruction differs")
    bounds={}
    for name in POINTS:
        samples=[row["samples"][name] for row in replayed]
        if len({tuple(s["cell"]) for s in samples})!=1:
            bounds[name]={"state":"UNKNOWN","reason":"NATIVE_CELL_CHANGED"}
        else:
            bounds[name]=feasible_bounds([s["accum_kg_m2"] for s in samples],[p["packingError"] for p in packing])
        bounds[name]["rejected_raw_intervals"]=[{"lead":v["lead"],"reason":v.get("reason"),
            "previous_accum_kg_m2":samples[v["lead"]-2]["accum_kg_m2"] if v["lead"]>1 else 0,
            "current_accum_kg_m2":samples[v["lead"]-1]["accum_kg_m2"]}
            for v in mass[name]["intervals"] if v["state"]!="VERIFIED"]
    return {"schema":"arome-mass-packing-shadow/1","cycle":CYCLE,"operational":False,"retrospective":True,
            "archive_artifact":ARTIFACT,"expected_archive_zip_sha256":ARTIFACT_SHA,
            "capture_receipt_sha256":sha256(receipt_bytes).hexdigest(),"raw_bytes":received,
            "originals_verified":len(replayed),"replay_equal":True,"packing":packing,"mass":mass,
            "packing_bounds":bounds,"slr_shadow":depth_shadow(mass),"skill_verified":False}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    report=replay(a.source)
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"originals_verified":report["originals_verified"],"raw_bytes":report["raw_bytes"],
         "capture_receipt_sha256":report["capture_receipt_sha256"],
         "points":{name:{"packing_state":v["state"],"total_bounds":v.get("total_kg_m2"),
                         "rejected":v["rejected_raw_intervals"],
                         "slr_total":report["slr_shadow"][name]["total_scenarios"]} for name,v in report["packing_bounds"].items()}},allow_nan=False))
