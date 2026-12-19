#!/usr/bin/env python3
"""Compare model-native SWE and independent profile phase on identical member-hours.
Native SWE is a model diagnostic, not observed truth; no calibration or phase replacement.
"""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import hashlib
import json
from pathlib import Path
import regional_grid_phase as pilot
import regional_grid_slr as slr
import regional_grid_5d as grid

def native_category(pr,swe,snow):
    if not all(grid.finite(v) for v in (pr,swe,snow)) or min(pr,swe,snow)<0:
        return "MISSING_OR_NEGATIVE"
    if swe>pr+.15 or abs(snow-.7*swe)>.15:
        return "MASS_CONFLICT"
    if pr<pilot.phase.PR_MIN:
        return "DRY_OR_TRACE"
    # Explicit experimental tolerance: avoid calling rounded traces pure snow/rain.
    f=min(1,max(0,swe/pr))
    return "SOLID_DOMINANT" if f>=.9 else "LIQUID_DOMINANT" if f<=.1 else "MIXED"

def evaluate(ts,data,loc,start,end,levels):
    n=int((end-start).total_seconds()/3600)
    ix={t:i for i,t in enumerate(ts)}
    expected=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(1,n+1)]
    if any(t not in ix for t in expected): return {"state":"UNKNOWN","reason":"missing interval"}
    ids=[ix[t] for t in expected]
    heights={"native_surface_plus_2m":loc[2]+2,"2000m":2000,"2500m":2500}
    out={}
    for label,z in heights.items():
        tab=defaultdict(Counter); masses=defaultdict(Counter); causes=Counter()
        native_qc=Counter(); totals=Counter(); bounds=[]; solid_fractions=[]
        conditional=Counter()
        for mid in sorted(data["snowfall"],key=str):
            h={k:v[mid] for k,v in data.items()}
            row={"elevation":loc[2],"hourly":{"time":ts,**h},"hourly_units":pilot.FIELDS}
            member=Counter(); complete=True
            for i in ids:
                pr=h["precipitation"][i]; swe=h[slr.SWE][i]; snow=h["snowfall"][i]
                category=native_category(pr,swe,snow)
                native_qc[category]+=1
                if category in ("MISSING_OR_NEGATIVE","MASS_CONFLICT"):
                    complete=False;continue
                if category=="DRY_OR_TRACE": continue
                totals["paired_native_wet_hours"]+=1
                totals["native_wet_mm"]+=pr
                totals["native_swe_mm"]+=swe
                member["pr"]+=pr;member["swe"]+=swe
                kind,reason,_=pilot.classify(row,i,z,levels)
                tab[category][kind]+=1
                masses[category][kind]+=pr
                if reason: causes[reason]+=1
                member[kind]+=pr
                if kind=="UNKNOWN":
                    totals["unknown_wet_hours"]+=1
                    if category=="SOLID_DOMINANT": totals["unknown_with_native_solid"]+=1
                    if reason=="PHASE_AMBIGUOUS":
                        nodes,why=pilot.profile(row,i,z,levels)
                        if nodes is not None:
                            cloud=pilot.phase.capas_nubosas(nodes)
                            ice=pilot.phase.glaciacion(cloud,pr)
                            d=pilot.phase.fase_en_cota(nodes,z,pr,ice,cloud)
                            conditional[(ice.get("estado","UNKNOWN"),d.get("fase_si_hielo","UNKNOWN"),d.get("fase_sin_hielo","UNKNOWN"))]+=1
            if complete and member["pr"]>0:
                solid_fractions.append(100*member["swe"]/member["pr"])
                if z>=loc[2]+2:
                    bounds.append((100*member["nieve"]/member["pr"],
                        100*(member["nieve"]+member["mixta"]+member["UNKNOWN"])/member["pr"]))
        count=totals["paired_native_wet_hours"]
        out[label]={"height_m":z,"native_qc":dict(native_qc),"counts":{k:dict(v) for k,v in tab.items()},
                    "native_precip_mm":{k:dict(v) for k,v in masses.items()},"reasons":dict(causes),
                    "totals":dict(totals),"resolved_wet_pct":round(100*(count-totals["unknown_wet_hours"])/count,2) if count else None,
                    "native_solid_fraction_pct":slr.residual.stats(solid_fractions) if len(solid_fractions)==pilot.N else None,
                    "phase_lower_pct":slr.residual.stats([v[0] for v in bounds]) if len(bounds)==pilot.N else None,
                    "phase_upper_pct":slr.residual.stats([v[1] for v in bounds]) if len(bounds)==pilot.N else None,
                    "glaciation_scenarios":[{"glaciation":k[0],"ice":k[1],"no_ice":k[2],"hours":v} for k,v in conditional.most_common()]}
    return {"state":"DIAGNOSTIC" if any(h["totals"].get("paired_native_wet_hours",0) for h in out.values()) else "UNKNOWN","heights":out}

def replay(src,out):
    m=json.loads((src/"manifest.json").read_text())
    start,end=map(dt.datetime.fromisoformat,(m["start"],m["end"]))
    report={"experimental":True,"source_manifest_sha256":hashlib.sha256((src/"manifest.json").read_bytes()).hexdigest(),
            "period":[m["start"],m["end"]],"nodes":{},"note":"Native surface +2m is comparable only approximately; 2000/2500m are conditional profile diagnostics with native mass weights. Native SWE is not truth. No pooling, calibration or substitution."}
    for key,rec in m["nodes"].items():
        result={"state":"UNKNOWN"}
        report["nodes"][key]=result
        if not rec.get("file"):continue
        if Path(rec["file"]).name!=rec["file"]:raise ValueError("invalid path")
        raw=(src/rec["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=rec["sha256"]:raise ValueError("hash mismatch")
        row=json.loads(raw)
        loc=[row.get(k) for k in ("latitude","longitude","elevation")]
        if loc!=rec.get("location") or not all(grid.finite(v) for v in loc):raise ValueError("location mismatch")
        audit,active,missing,bad=pilot.prepare(row)
        result.update(location=loc,unsupported_levels=missing,invalid_fields=bad)
        if bad:continue
        ts,data=slr.parse(row,active)
        levels=tuple(p for p in pilot.LEVELS if p not in missing)
        result.update(evaluate(ts,data,loc,start,end,levels))
    out.mkdir(parents=True,exist_ok=True)
    grid.write_json(out/"manifest.json",report)
    compact={}
    for k,r in report["nodes"].items():
        compact[k]={a:b for a,b in r.items() if a!="heights"}
        compact[k]["heights"]={z:{a:b for a,b in h.items() if a!="native_precip_mm"} for z,h in r.get("heights",{}).items()}
    print(json.dumps({"nodes":compact},ensure_ascii=False,allow_nan=False))
    return any(r["state"]=="DIAGNOSTIC" for r in report["nodes"].values())

def selftest():
    assert native_category(10,10,7)=="SOLID_DOMINANT"
    assert native_category(10,0,0)=="LIQUID_DOMINANT"
    assert native_category(10,5,3.5)=="MIXED"
    assert native_category(1,2,1.4)=="MASS_CONFLICT"
    assert native_category(1,None,0)=="MISSING_OR_NEGATIVE"
    assert native_category(0,0,0)=="DRY_OR_TRACE"
    print("native phase contrast selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("phase"))
    p.add_argument("--out",type=Path,default=Path("regional-phase-contrast"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if replay(a.source,a.out) else 2)
