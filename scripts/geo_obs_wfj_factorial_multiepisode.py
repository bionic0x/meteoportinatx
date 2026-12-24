"""Additional frozen WFJ episodes and causal albedo sensitivity, no operational claim."""
import argparse
from datetime import datetime, timedelta
import json
import math
from pathlib import Path

import geo_obs_wfj_energy_hydraulic_factorial as f
import geo_obs_wfj_march_energy_coupled as e
import geo_obs_wfj_spring_preferential as p
import geo_obs_wfj_sno_initializer as s
import geo_obs_wfj_march_radiation_instruments as r
import geo_obs_wfj_dual_domain_march as d

DATES = ("20170328", "20170330", "20170404")
FLOOR = .55
TAU_SECONDS = 5*86400


def admitted(v):
    sw, osw = v["ISWR"], v["OSWR"]
    return (sw is not None and osw is not None and sw >= 50 and
            0 <= osw <= sw and v["HS"] is not None and v["HS"] > .05)


def alpha_prior(rows, start):
    prior = [(t,v) for t,v in rows if start-timedelta(days=1)<=t<start and admitted(v)]
    if not prior:
        return None,0
    return math.fsum(v["OSWR"] for _,v in prior)/math.fsum(v["ISWR"] for _,v in prior),len(prior)


def aged(alpha0, seconds):
    if not 0<=alpha0<=1 or not math.isfinite(seconds):
        raise ValueError("albedo domain")
    # Never brighten through ageing alone if antecedent albedo is below floor.
    floor=min(FLOOR,alpha0)
    return floor+(alpha0-floor)*math.exp(-max(0.,seconds)/TAU_SECONDS)


def run(previous, raw, files, date):
    profile=next(x for x in previous["profiles"] if x["date"]==date)
    state=profile["states"][0]
    if s.sha(files[profile["member"]])!=state["sha256"]:
        raise ValueError("initial profile identity")
    start=datetime.fromisoformat(state["fixed_utc_plus_one_label"])
    end=start+timedelta(days=1)
    _,_,rows=s.observations(raw)
    left=max(t for t,_ in rows if t<=start)
    right=min(t for t,_ in rows if t>=end)
    seq=[(t,v) for t,v in rows if left<=t<=right]
    base={"schema":"wfj-factorial-multiepisode/1","date":date,"source_sha256":s.sha(raw),
          "initial_profile_sha256":state["sha256"],"expected_labels":48,
          "operational":False,"physical_validation":False,"ledger_eligible":False}
    if len(seq) not in (49,50) or any(b[0]-a[0]!=s.STEP for a,b in zip(seq,seq[1:])):
        return {**base,"state":"UNKNOWN_NONCONTIGUOUS"}
    if any(v["PSUM"]!=0 for _,v in seq):
        return {**base,"state":"OUTSIDE_ZERO_PRECIPITATION_SCOPE",
                "positive_precipitation_labels":sum(v["PSUM"] is not None and v["PSUM"]>0 for _,v in seq)}
    shadow,_,_=r.night_possible(seq)
    prefix=[]
    for t,v in shadow:
        if not s.valid(v):
            break
        prefix.append((t,v))
    duration=(min(end,prefix[-1][0])-start).total_seconds() if prefix else 0
    if len(prefix)<2 or duration<=0:
        return {**base,"state":"UNKNOWN_NO_FORCING_PREFIX"}
    prior,nprior=alpha_prior(rows,start)
    obs,counts=f.optics(prefix)
    optics={"fixed":None,"observed":obs}
    if prior is not None:
        optics["aged"]={s.utc(t):(1-aged(prior,(t-start).total_seconds()))*v["ISWR"] for t,v in prefix}
    cases=[("E0","fixed",False),("E1","observed",False),("E2","fixed",True),("E3","observed",True)]
    if prior is not None:
        cases.extend([("E4","aged",False),("E5","aged",True)])
    runs={}
    for name,mode,preferential in cases:
        params=d.CASES["PREFERENTIAL_ISOLATED" if preferential else "MATRIX_CONTROL"]
        runs[name]=e.replay(prefix,start,state["layers"],params,name,
                            hydraulic_step=p.router(preferential,1800. if preferential else None,1.,[]),
                            shortwave_absorbed=optics[mode],duration_seconds=duration,
                            checkpoint_context={"date":date,"case":name,"source_sha256":s.sha(raw)})
    maps={k:{x["utc"]:x for x in q["points"] if x["observed_tss_c"] is not None
              and x["radiance_equivalent_skin_c"] is not None} for k,q in runs.items()}
    common=sorted(set.intersection(*(set(m) for m in maps.values())))
    scores={k:s.metric([(m[t]["radiance_equivalent_skin_c"],m[t]["observed_tss_c"]) for t in common]) for k,m in maps.items()}
    if seq[0][1]["TSS"] is not None:
        scores["persistence"]=s.metric([(seq[0][1]["TSS"]-273.15,maps["E0"][t]["observed_tss_c"]) for t in common])
    drain={k:math.fsum(m[common[-1]]["runoff_mm_by_domain"]) for k,m in maps.items()} if common else None
    outcome={"state":"DESCRIPTIVE_COMPLETE" if duration==86400 and all(q["status"]=="COMPLETE" for q in runs.values()) else "DESCRIPTIVE_PARTIAL",
             "admitted_duration_s":duration,"common_labels":len(common),"last_common_utc":common[-1] if common else None,
             "prior_albedo":prior,"prior_labels":nprior,"tau_days":5,"floor":FLOOR,
             "observed_optical_support":counts,"tss_scores":scores,"drainage_mm_at_common_endpoint":drain,
             "observed_optics_factorial":f.factorial(drain) if drain else None,
             "causal_optics_factorial":f.factorial(dict(E0=drain["E0"],E1=drain["E4"],E2=drain["E2"],E3=drain["E5"])) if drain and "E4" in drain else None,
             "runs":{k:{j:q[j] for j in ("status","elapsed_seconds","mass_residual","energy_residual")} for k,q in runs.items()}}
    return {**base,**outcome,"limitations":["Same site and season, separate nonoverlapping 24h cases, not independent climate holdout.",
        "Observed forcing even for antecedent-only albedo; no forecast skill.",
        "Ageing time scale and floor prescribed hypotheses, not fit. No snowfall reset, wetness feedback or calibrated optics.",
        "No runoff observation score without certified LYSI support."]}


def self_test():
    assert aged(.8,0)==.8
    assert .55<aged(.8,86400)<.8
    assert aged(.4,86400)==.4
    start=datetime(2017,3,28,8,30)
    a={"ISWR":100.,"OSWR":70.,"HS":1.}
    b={"ISWR":100.,"OSWR":90.,"HS":1.}
    assert alpha_prior([(start-timedelta(hours=1),a),(start,b)],start)==(.7,1)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date",choices=DATES)
    parser.add_argument("--out",type=Path)
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        self_test()
    else:
        if not args.date or not args.out:
            parser.error("--date and --out required")
        _,files=s.original()
        result=run(p.frozen(),s.source(),files,args.date)
        with args.out.open("x") as stream:
            json.dump(result,stream,indent=2,allow_nan=False)
            stream.write("\n")
        print(json.dumps(result,allow_nan=False))
