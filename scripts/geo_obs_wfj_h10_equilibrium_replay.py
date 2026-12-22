"""Frozen 24h H10 equilibrium sensitivity with strict common temporal support."""
import argparse
from datetime import datetime,timedelta
import json
import math
from pathlib import Path

from alp_surface_energy import Pack
from geo_obs_h10_equilibrium_phase import advance,enthalpy
from geo_obs_h10_skin_shadow import CONDUCTANCE,skin
from geo_obs_h11_mass_exchange import totals
import geo_obs_wfj_sno_initializer as s
import geo_obs_wfj_sno_nocturnal_shadow as n
import geo_obs_wfj_march_radiation_instruments as r
import geo_obs_wfj_spring_preferential as p


def daylight(v):
    return (v["ISWR"] is not None and v["OSWR"] is not None
            and v["ISWR"]>=50 and 0<=v["OSWR"]<=v["ISWR"]
            and v["HS"] is not None and v["HS"]>.05)


def alpha(v):
    return v["OSWR"]/v["ISWR"] if daylight(v) else .8


def simulate(seq,start,initial,g,dtmax,variable):
    end=start+timedelta(days=1)
    pack=initial
    energy=[]; vapor=[]; points=[]; elapsed=0.; wet_seconds=0.; steps=0
    status="COMPLETE"
    for (ta,a),(tb,b) in zip(seq,seq[1:]):
        if ta>=end:
            break
        if not s.valid(a) or not s.valid(b):
            status="FORCING_REJECTED";break
        lo=max(ta,start);hi=min(tb,end)
        duration=(hi-lo).total_seconds()
        if duration<=0:
            continue
        fa,fb=n.exact_forcing(a,2540.),n.exact_forcing(b,2540.)
        local=0.
        while duration-local>1e-8:
            dt=min(duration-local,dtmax)
            w=((lo-ta).total_seconds()+local+dt/2)/1800
            met={k:fa[k]+(fb[k]-fa[k])*w for k in fa}
            sw=a["ISWR"]+(b["ISWR"]-a["ISWR"])*w
            lw=a["ILWR"]+(b["ILWR"]-a["ILWR"])*w
            qa=a["ISWR"]*(1-alpha(a));qb=b["ISWR"]*(1-alpha(b))
            absorp=(qa+(qb-qa)*w)/sw if variable and sw>0 else .2
            q=advance(pack,met,sw,lw,g,dt,albedo=1-min(1.,max(0.,absorp)))
            if not q["committed"]:
                status=q["status"];break
            pack=q["pack"];energy.append(q["net_external_j_m2"]);vapor.append(q["vapor_kg_m2"])
            if pack.liquid>0:
                wet_seconds+=dt
            local+=dt;elapsed+=dt;steps+=1
        if status!="COMPLETE":
            break
        if hi==tb:
            t=skin(-pack.cold/(2100*pack.ice),fb,b["ISWR"],b["ILWR"],g,albedo=alpha(b) if variable else .8)["skin_c"]
            points.append({"utc":s.utc(tb),"pred":t,"obs":None if b["TSS"] is None else b["TSS"]-273.15,
                           "liquid_mm":pack.liquid,"swe_mm":pack.ice+pack.liquid})
    if status=="COMPLETE" and abs(elapsed-86400)>1e-6:
        status="INCOMPLETE"
    mr=pack.ice+pack.liquid-initial.ice-initial.liquid-math.fsum(vapor)
    er=enthalpy(pack)-enthalpy(initial)-math.fsum(energy)
    if abs(mr)>1e-8 or abs(er)>1e-5:
        raise ArithmeticError("trajectory conservation")
    return {"status":status,"elapsed_seconds":elapsed,"wet_seconds":wet_seconds,
            "steps":steps,"final_swe_mm":pack.ice+pack.liquid,"final_liquid_mm":pack.liquid,
            "final_cold_j_m2":pack.cold,"mass_residual":mr,"energy_residual":er,"points":points}


def run(raw,previous,files):
    _,_,rows=s.observations(raw);result=[]
    for profile in previous["profiles"]:
        state=profile["states"][0]
        if s.sha(files[profile["member"]])!=state["sha256"]:
            raise ValueError("profile identity")
        start=datetime.fromisoformat(state["fixed_utc_plus_one_label"]);end=start+timedelta(days=1)
        left=max(t for t,_ in rows if t<=start);right=min(t for t,_ in rows if t>=end)
        seq=[(t,v) for t,v in rows if left<=t<=right]
        base={"date":profile["date"],"expected_labels":48}
        if len(seq) not in (49,50) or any(b[0]-a[0]!=s.STEP for a,b in zip(seq,seq[1:])):
            result.append({**base,"state":"UNKNOWN_SUPPORT"});continue
        if any(v["PSUM"]!=0 for _,v in seq):
            result.append({**base,"state":"OUTSIDE_DRY_FORCING_SCOPE"});continue
        seq,_,_=r.night_possible(seq)
        m,e=totals(state["layers"])
        if e>0:
            result.append({**base,"state":"INITIAL_STATE_NOT_DRY"});continue
        initial=Pack(m,0.,-e)
        cases={}
        for g in CONDUCTANCE:
            for dt in (15.,30.):
                for variable in (False,True):
                    key=f"G{g:g}_DT{dt:g}_{'OBS' if variable else 'FIX'}"
                    cases[key]=simulate(seq,start,initial,g,dt,variable)
        maps={k:{v["utc"]:v for v in q.pop("points") if v["pred"] is not None and v["obs"] is not None} for k,q in cases.items()}
        common=sorted(set.intersection(*(set(m) for m in maps.values())))
        scores={k:s.metric([(m[t]["pred"],m[t]["obs"]) for t in common]) for k,m in maps.items()}
        if seq[0][1]["TSS"] is not None:
            first=next(iter(maps.values()))
            scores["persistence"]=s.metric([(seq[0][1]["TSS"]-273.15,first[t]["obs"]) for t in common])
        result.append({**base,"state":"DESCRIPTIVE","common_labels":len(common),"scores":scores,
                       "initial_swe_mm":m,"runs":cases})
    return {"schema":"h10-equilibrium-wfj/1","source_sha256":s.sha(raw),"episodes":result,
            "operational":False,"physical_validation":False,"ledger_eligible":False,
            "limitations":["Equilibrium bulk only; no stratified liquid or drainage.",
                           "Observed albedo is retrospective conditioning, not predictive skill.",
                           "Snowfall/rain excluded; no extrapolation of missing time support."]}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    _,files=s.original()
    report=run(s.source(),p.frozen(),files)
    with args.out.open("x") as stream:
        json.dump(report,stream,indent=2,allow_nan=False)
        stream.write("\n")
    print(json.dumps(report,allow_nan=False))
