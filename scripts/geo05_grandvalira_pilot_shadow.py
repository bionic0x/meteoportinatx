"""Join immutable candidate-hour forcing to existing directional shadow kernel."""
import argparse
import json
from pathlib import Path
import tempfile
import zipfile

from alp_microclimate import finite, utc
from alp_radiation_preserve import ARTIFACTS, restore_zip
from archive_store import GDriveStore
from geo05_grandvalira_native_coverage import sha
from geo05_grandvalira_shadow import solar_terms, paired, RADII, METHODS, EXPECTED_AZ

PINS = {
    "pilot": (17322475671, 114307, "ca74f9a1602874c46d0d4c6b46d38906ed453e930319db7b268b39107595466e", "pilot-forcing.json"),
    "horizon": (17304133904, 387554, "40a13ef5f34ce339b87aeeeec1409c4a1aaf175753ab6937db1231cdae6f51d7", "horizons.json"),
}
KEYS = ["unshadowed"] + [f"{r}_{m}" for r in RADII for m in METHODS]


def join_horizons(pilot, horizon):
    if (pilot["schema"]!="geo05-grandvalira-strata-forcing/1"
            or horizon["schema"]!="geo05-grandvalira-horizon/1"
            or pilot["operational"] is not False or horizon["operational"] is not False
            or horizon["source_sha256"]["terrain"]!=pilot["source_sha256"]["terrain"]
            or horizon["azimuth_deg"]!=EXPECTED_AZ or horizon["radii_m"]!=list(RADII)):
        raise ValueError("incompatible frozen receipts")
    by={s["osm_id"]:s for s in horizon["assets"]}
    if len(by)!=573 or len(horizon["assets"])!=573:
        raise ValueError("horizon inventory differs")
    selected=pilot["selected_candidates"]
    if len(selected)!=pilot["unique_candidates"] or len(selected)!=28:
        raise ValueError("pilot inventory differs")
    out={}
    for ident,s in selected.items():
        h=by[ident]
        if (s["osm_id"]!=ident or any(abs(s[k]-h[k])>1e-7 for k in ("lat","lon"))
                or abs(s["z_m"]-h["archived_relief_z_m"])>1e-7):
            raise ValueError("coordinate or elevation mismatch")
        a,b=(h["radii"][str(r)]["horizon_deg"] for r in RADII)
        if len(a)!=72 or len(b)!=72 or any(x is not None and (not finite(x) or not 0<=x<=90) for x in a+b):
            raise ValueError("invalid horizon angles")
        if any(finite(x) and finite(y) and x>y+1e-9 for x,y in zip(a,b)):
            raise ValueError("non-nested horizons")
        out[ident]=h["radii"]
    return out


def shadow_row(s, row, hr):
    terms=solar_terms(s,utc(row["time_utc"]),hr)
    p=paired(row["ghi_w_m2"],s["slope"],terms,.5)
    previous=row["slope_solar_hypothesis_w_m2"]
    if p is not None and (previous is None or abs(p["unshadowed"]-previous)>1e-8):
        raise ArithmeticError("unshadowed projection differs from pilot")
    if p is not None and any(not finite(v) or v<0 for v in p.values()):
        raise ArithmeticError("invalid projected flux")
    joint=row["joint_supported"] is True and p is not None
    return dict(row, shadow_w_m2=p, shadow_joint_supported=joint)


def summarize(rows, joint_only=False):
    valid=[r for r in rows if r["shadow_w_m2"] is not None and
           (not joint_only or r["shadow_joint_supported"])]
    energy={k:sum(r["shadow_w_m2"][k]*.0036 for r in valid) for k in KEYS}
    baseline=energy["unshadowed"]
    return {"known":len(valid),"positive_ghi":sum(r["ghi_w_m2"]>0 for r in valid),
            "sample_energy_sum_mj_m2":energy if valid else None,
            "relative_reduction":{k:1-energy[k]/baseline if baseline>0 else None for k in KEYS[1:]}}


def evaluate(pilot,horizon):
    hrs=join_horizons(pilot,horizon)
    selected=pilot["selected_candidates"]
    models={}
    axis=None
    for model,rec in pilot["models"].items():
        rows=rec["rows"]
        pairs={(r["osm_id"],r["time_utc"]) for r in rows}
        times=sorted({r["time_utc"] for r in rows})
        if len(times)!=72 or len(rows)!=2016 or len(pairs)!=2016 or pairs!={(s,t) for s in selected for t in times}:
            raise ValueError("pilot temporal support differs")
        if axis is None:
            axis=times
        if times!=axis or any((utc(b)-utc(a)).total_seconds()!=3600 for a,b in zip(times,times[1:])):
            raise ValueError("non-common hourly axis")
        shaded=[shadow_row(selected[r["osm_id"]],r,hrs[r["osm_id"]]) for r in rows]
        all_solar=summarize(shaded)
        joint=summarize(shaded,True)
        if joint["known"]>rec["joint_supported"] or all_solar["known"]>rec["known_slope_solar"]:
            raise ArithmeticError("shadow expanded original support")
        models[model]={"requested_cycle":rec["requested_cycle"],"expected":2016,
                       "original_joint_supported":rec["joint_supported"],
                       "all_solar":all_solar,"joint":joint,"rows":shaded}
    return {"schema":"geo05-grandvalira-pilot-shadow/1","operational":False,
            "calibrated":False,"actual_melt":None,"actual_production":None,
            "unique_candidates":len(selected),"beam_fraction":.5,"ground_albedo":.8,
            "cycle_attestation":pilot["cycle_attestation"],"models":models,
            "limitations":["Direct beam only; diffuse and ground reflection unchanged.",
                           "Sum of sample flux-hours, not area-weighted domain energy.",
                           "Unknown support stays unknown; no longwave or snow energy balance."]}


def run(store,out):
    inputs={}
    receipts=[]
    with tempfile.TemporaryDirectory() as d:
        for key,(aid,size,digest,member) in PINS.items():
            if ARTIFACTS[aid][1:]!=(size,digest):
                raise ValueError("archive registry pin differs")
            path=Path(d)/(key+".zip")
            receipts.append(restore_zip(store,aid,path))
            if sha(path.read_bytes())!=digest:
                raise ValueError("archive hash differs")
            with zipfile.ZipFile(path) as z:
                if z.testzip() is not None or z.namelist()!=[member]:
                    raise ValueError("archive members or CRC differ")
                inputs[key]=json.loads(z.read(member))
        result=evaluate(inputs["pilot"],inputs["horizon"])
    result["restored_archives"]=receipts
    out.mkdir(parents=True,exist_ok=False)
    (out/"pilot-shadow.json").write_text(json.dumps(result,allow_nan=False)+"\n")
    print(json.dumps({k:{a:v for a,v in x.items() if a!="rows"} for k,x in result["models"].items()}))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(GDriveStore(),p.parse_args().out)
