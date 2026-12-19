"""Frozen spatial pilot: separate vertical, wind and solar support; no production."""
import argparse
from collections import Counter, defaultdict
import json
from datetime import timedelta
from pathlib import Path
import tempfile
import zipfile

from alp_microclimate import interpolate, finite, utc
from alp_radiation_preserve import ARTIFACTS, restore_zip
from archive_store import GDriveStore
from geo05_grandvalira_native_coverage import verify_plan, sha, sample_column, missing_reason
from geo05_grandvalira_forcing import forcing
from geo05_grandvalira_solar import relief, apply_sx, solar_geometry, transpose
from geo05_grandvalira_strata import run as strata_run, SOURCE

PINS = {
    "forcing": (17302904226, "819d119bef8394cd8c8a48b0e38a67df6edabe670045f56e8ca8284e2dbbe4c4"),
    "thermal": (17238009090, "62ddb360a1d8ee0058317be7e8b59de0cba2b1c44f90f324c700c6d12ce1a5aa"),
}


def select(strata, assets):
    by = {s["osm_id"]:s for s in assets}
    if len(by)!=len(assets) or len(assets)!=strata["candidate_count"]:
        raise ValueError("candidate inventory differs")
    roles = {}
    for row in strata["strata"]:
        for role in ("pilot_all","pilot_controlled"):
            ident = row[role]
            if ident is not None:
                if ident not in by:
                    raise ValueError("pilot missing from thermal plan")
                roles.setdefault(ident,[]).append({"role":role,"lower_m":row["lower_m"],
                                                   "aspect":row["aspect"]})
    return {ident:dict(by[ident], pilot_roles=rs) for ident,rs in sorted(roles.items())}


def sample(asset, pts, w, direction, ghi, time):
    v = interpolate(pts,asset["z_m"]+2)
    tw = v["tw_c"] if v is not None and finite(v.get("tw_c")) else None
    pair = apply_sx(v,asset,w,direction,time) if tw is not None and w is not None and direction is not None else None
    corrected = pair[1] if pair is not None and finite(pair[1]) else None
    # Fixed exploratory direct-horizontal fraction and ground reflectance;
    # explicitly not shadowed, measured or a radiative energy balance.
    solar = transpose(ghi,asset["slope"],solar_geometry(asset["lat"],asset["lon"],time,
                      asset["slope"],asset["aspect"]),.5,.8)
    return {"tw_profile_c":tw,"tw_sx_tpi_c":corrected,
            "vertical_qc":("OK" if tw is not None else missing_reason(pts,asset["z_m"]+2) if v is None else "invalid_tw"),
            "wind10_ms":w,"wind_direction_deg":direction,"ghi_w_m2":ghi,
            "slope_solar_hypothesis_w_m2":solar,
            "joint_supported":tw is not None and corrected is not None and solar is not None}


def empty(reason):
    return {"tw_profile_c":None,"tw_sx_tpi_c":None,"vertical_qc":reason,
            "wind10_ms":None,"wind_direction_deg":None,"ghi_w_m2":None,
            "slope_solar_hypothesis_w_m2":None,"joint_supported":False}


def candidate_coverage(rows, selected, times):
    """Keep unknown coverage separate from known non-eligibility per candidate."""
    grouped=defaultdict(list)
    for row in rows:
        ident=row["osm_id"]
        if ident not in selected:
            raise ValueError("unexpected pilot identity")
        grouped[ident].append(row)
    axis={t.isoformat() for t in times}
    if len(axis)!=len(times) or set(grouped)!=set(selected):
        raise ValueError("incomplete or duplicate pilot support")
    result={}
    for ident, group in sorted(grouped.items()):
        if len(group)!=len(axis) or {x["time_utc"] for x in group}!=axis:
            raise ValueError("candidate temporal support differs")
        n=len(group)
        tw=sum(x["tw_profile_c"] is not None for x in group)
        sx=sum(x["tw_sx_tpi_c"] is not None for x in group)
        wind=sum(x["wind10_ms"] is not None and x["wind_direction_deg"] is not None for x in group)
        ghi=sum(x["ghi_w_m2"] is not None for x in group)
        solar=sum(x["slope_solar_hypothesis_w_m2"] is not None for x in group)
        joint=sum(x["joint_supported"] is True for x in group)
        counts=dict(Counter(x["vertical_qc"] for x in group))
        if counts.get("OK",0)!=tw or joint>min(tw,sx,wind,solar):
            raise ArithmeticError("candidate coverage inconsistent")
        cold={}
        for threshold in (-2,-4):
            cold[str(threshold)]={
                "profile_known_cold":sum(x["tw_profile_c"] is not None and x["tw_profile_c"]<=threshold for x in group) if tw else None,
                "profile_unknown":n-tw,
                "sx_known_cold":sum(x["tw_sx_tpi_c"] is not None and x["tw_sx_tpi_c"]<=threshold for x in group) if sx else None,
                "sx_unknown":n-sx}
        result[ident]={"expected_hours":n,"known_tw":tw,"known_sx_tpi":sx,
                       "known_wind_vector":wind,"known_ghi":ghi,"known_slope_solar":solar,
                       "joint_supported":joint,"vertical_qc_counts":counts,"cold_samples":cold,
                       "complete_joint_support":joint==n,"pilot_roles":selected[ident]["pilot_roles"]}
    return result


def evaluate(forcing_zip, thermal_zip, terrain=SOURCE):
    for path,key in ((forcing_zip,"forcing"),(thermal_zip,"thermal")):
        if sha(path.read_bytes())!=PINS[key][1]:
            raise ValueError("frozen archive digest differs")
    strata=strata_run(terrain)
    with zipfile.ZipFile(forcing_zip) as nz, zipfile.ZipFile(thermal_zip) as tz:
        if nz.testzip() is not None or tz.testzip() is not None:
            raise ValueError("archive CRC differs")
        receipt=json.loads(nz.read("receipt.json"))
        raw=tz.read("thermal-plan.json")
        groups=verify_plan(raw,receipt)
        assets=[s for ss in groups.values() for s in ss if s["kind"]=="cannon"]
        terrain_sha=relief(terrain,assets)
        selected=select(strata,assets)
        times=[utc(receipt["start_utc"])+timedelta(hours=i) for i in range(receipt["hours"])]
        if len(times)!=72:
            raise ValueError("expected 72 hours")
        models={}
        for model,rec in receipt["models"].items():
            cols={}
            for cell in {s["cell"] for s in selected.values()}:
                c=rec["cells"].get(cell,{})
                if "response_sha256" not in c:
                    continue
                payload=nz.read(f"{model}-{cell.replace(':','-')}.json")
                if sha(payload)!=c["response_sha256"]:
                    raise ValueError("response digest differs")
                row=json.loads(payload)
                if row.get("utc_offset_seconds")!=0:
                    raise ValueError("non UTC response")
                axis=[utc(t) for t in row["hourly"]["time"]]
                if axis!=sorted(set(axis)):
                    raise ValueError("invalid source axis")
                cols[cell]=(row,{t:i for i,t in enumerate(axis)})
            rows=[]
            for ident,s in selected.items():
                entry=cols.get(s["cell"])
                for time in times:
                    if entry is None or time not in entry[1]:
                        v=empty("missing_response_or_hour")
                    else:
                        row,idx=entry
                        i=idx[time]
                        v=sample(s,sample_column(row,model,i),
                                 forcing(row,model,"wind_speed_10m",i),
                                 forcing(row,model,"wind_direction_10m",i),
                                 forcing(row,model,"shortwave_radiation",i),time)
                    rows.append(dict(v,osm_id=ident,time_utc=time.isoformat()))
            expected=len(selected)*72
            if len(rows)!=expected or len({(x["osm_id"],x["time_utc"]) for x in rows})!=expected:
                raise ArithmeticError("pilot support accounting differs")
            models[model]={"requested_cycle":rec.get("requested_cycle"),
                           "source_status":rec["status"],"expected":expected,
                           "known_tw":sum(x["tw_profile_c"] is not None for x in rows),
                           "known_sx_tpi":sum(x["tw_sx_tpi_c"] is not None for x in rows),
                           "known_slope_solar":sum(x["slope_solar_hypothesis_w_m2"] is not None for x in rows),
                           "joint_supported":sum(x["joint_supported"] for x in rows),
                           "by_candidate":candidate_coverage(rows,selected,times),"rows":rows}
    return {"schema":"geo05-grandvalira-strata-forcing/1","operational":False,
            "calibrated":False,"actual_production":None,"sector_assignment":None,
            "cycle_attestation":receipt.get("cycle_attestation"),
            "source_sha256":{"forcing":PINS["forcing"][1],"thermal":PINS["thermal"][1],
                             "terrain":terrain_sha,"plan":sha(raw)},
            "selected_candidates":selected,"unique_candidates":len(selected),
            "strata_count":strata["strata_count"],"controlled_strata_count":strata["controlled_strata_count"],
            "models":models,"limitations":["Archived requested cycles, not provider-attested.",
               "Two-meter anchored profile interpolation; no extrapolation below terrain.",
               "Sx/TPI and solar projection are hypotheses; no terrain horizon or longwave.",
               "Selected candidates are not a representative sample or verified machines."]}


def run(store,out):
    with tempfile.TemporaryDirectory() as d:
        paths={}
        receipts=[]
        for key,(aid,digest) in PINS.items():
            if ARTIFACTS[aid][2]!=digest:
                raise ValueError("private pin differs")
            paths[key]=Path(d)/(key+".zip")
            receipts.append(restore_zip(store,aid,paths[key]))
        result=evaluate(paths["forcing"],paths["thermal"])
        result["restored_archives"]=receipts
    out.mkdir(parents=True,exist_ok=False)
    (out/"pilot-forcing.json").write_text(json.dumps(result,allow_nan=False)+"\n")
    print(json.dumps({"unique_candidates":result["unique_candidates"],
        "models":{k:{a:v for a,v in x.items() if a!="rows"} for k,x in result["models"].items()}}))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(GDriveStore(),p.parse_args().out)
