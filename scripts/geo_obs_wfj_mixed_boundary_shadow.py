#!/usr/bin/env python3
"""Replay a conservative phase mixture only as a shadow sensitivity; verify captured instrument originals."""
import argparse,io,json,subprocess,zipfile
from pathlib import Path
import geo_obs_h11_hydraulic_skin as h
import geo_obs_wfj_state_sensitivity as s
import geo_obs_wfj_skin_failure_audit as audit
from geo_obs_spatial_operator import canonical,sha

ART=17355893065
ZIP="a2e01ff34cec014858ade84b07cdf53545e665b0eca17a4594a4c3bd002f411c"
CAPTURE="ff33c7f9d567ad1bcaab4ff51cc8c56808ad1b8df1565de554e69fd2ca1181a8"
FORENSIC="00612e19934fd2e2c9189258b67aac8317f0c07658fa0e385c47835e7335d513"

def verified(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=4415098 or sha(raw)!=ZIP:
        raise ValueError("archive identity")
    prefix="wfj-complementary-originals/"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(set(z.namelist()))!=len(z.namelist()):raise ValueError("CRC")
        for name,pin in ((prefix+"receipt.json",CAPTURE),("wfj-skin-failure-audit.json",FORENSIC)):
            d=json.loads(z.read(name));hsh=d.pop("sha256_receipt")
            if hsh!=pin or sha(canonical(d))!=pin:raise ValueError("receipt identity")
            if pin==CAPTURE:cap=d
        files=[]
        for row in cap["sources"]:
            root=prefix+row["source"]+"/"
            m=z.read(root+"datacite.json")
            if sha(m)!=row["metadata"]["sha256"] or json.loads(m)["data"]["id"].lower()!=row["doi"]:
                raise ValueError("metadata identity")
            for q in row["resources"]:
                if q["status"]!="CAPTURED":continue
                data=z.read(root+q["file"])
                if len(data)!=q["bytes"] or sha(data)!=q["sha256"]:raise ValueError("resource identity")
                files.append({"file":root+q["file"],"sha256":q["sha256"],"bytes":len(data)})
                if q["file"].endswith(".zip"):
                    with zipfile.ZipFile(io.BytesIO(data)) as inner:
                        if inner.testzip() is not None:raise ValueError("nested CRC")
    if len(files)!=4:raise ValueError("resource inventory")
    return files

def mixed_skin(original,layers,met,sw,lw,dt,*,absorptivity=.2):
    q=original(layers,met,sw,lw,dt,absorptivity=absorptivity)
    if q is not None:return q
    a=audit.residuals(layers,met,sw,lw,dt,absorptivity)
    m=a["mixed_boundary_candidate"]
    if m is None or a["diagnosed_top"]["temperature_c"]!=0.:
        return None
    di,dl=m["solid_vapor"],m["liquid_vapor"]
    sensible,_,rate=h.turbulent(met["air_c"],met["dewpoint_c"],met["pressure_hpa"],met["wind_ms"],0.,h.COEFFICIENT)
    rad=absorptivity*sw+.99*(lw-h.SIGMA*273.15**4)
    latent=(h.LS*di+h.LV*dl)/dt
    net=rad+sensible+latent
    cond=0.
    if abs(net-cond)>1e-7 or abs(di+dl-rate*dt)>1e-10:
        raise ArithmeticError("mixed closure")
    return {"skin_c":0.,"solid_vapor":di,"liquid_vapor":dl,"radiative":rad,
            "sensible":sensible,"latent":latent,"net":net,"conduction":cond,
            "residual":net-cond,"melt_energy_w_m2":0.,"balance_residual_w_m2":net-cond,
            "phase":"MIXED_DEPOSITION_HYPOTHESIS"}

def run(raw,old,files):
    head,_,rows=s.observations(raw);idx={t:i for i,(t,_) in enumerate(rows)}
    alt=float(head["altitude"].split(";")[0]);results=[]
    original=h.skin
    for w in old["windows"]:
        for phase in s.PHASES:
            for case in s.CASES:
                prev=w["cases"][str(phase)][case]
                i=idx[s.local_label(w["start_utc"])]
                mixed=[]
                def wrapped(layers,met,sw,lw,dt,*,absorptivity=.2):
                    q=mixed_skin(original,layers,met,sw,lw,dt,absorptivity=absorptivity)
                    if q is not None and q["phase"]=="MIXED_DEPOSITION_HYPOTHESIS":
                        mixed.append({"solid_vapor":q["solid_vapor"],"liquid_vapor":q["liquid_vapor"],
                                      "residual_w_m2":q["residual"]})
                    return q
                h.skin=wrapped;s.skin=wrapped
                try:res=s.replay(rows[i:i+7],alt,phase,case,w["prior_alpha"])
                finally:h.skin=original;s.skin=original
                if not mixed and res!=prev:raise ValueError("unchanged path differs")
                if mixed or res!=prev:
                    results.append({"window_start_utc":w["start_utc"],"case":case,"phase":phase,
                                    "old_status":prev["status"],"mixed_steps":mixed,"new":res})
    return {"schema":"geo-obs-wfj-mixed-boundary-shadow/0.1","source_sha256":sha(raw),
            "old_shadow_receipt":audit.RECEIPT,"instrument_archive_sha256":ZIP,
            "instrument_capture_receipt":CAPTURE,"verified_resources":files,
            "attempted":735,"changed_paths":len(results),
            "rescued":sum(x["old_status"]=="SKIN_ROOT_UNSUPPORTED" and x["new"]["status"]=="COMPLETE" for x in results),
            "results":results,"limitations":["Only a zero-temperature positive deposition phase-switch gap is admitted.",
                "Scoped wrapper only; H11 production and frozen legacy functions unchanged. No calibration or physical validation."],
            "operational":False,"physical_validation":False,"ledger_eligible":False}

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True)
    p.add_argument("--archive");p.add_argument("--shadow");p.add_argument("--instruments");a=p.parse_args()
    d=run(s.source(a.archive),audit.frozen(a.shadow),verified(a.instruments))
    d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    print("WFJ mixed shadow",{k:v for k,v in d.items() if k!="results"})
    print("WFJ mixed paths",[(x["window_start_utc"],x["case"],x["phase"],x["old_status"],x["new"]["status"],len(x["mixed_steps"])) for x in d["results"]])
if __name__=="__main__":main()
