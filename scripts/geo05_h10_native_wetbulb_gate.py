"""Native IFS72 conditional wet-bulb/wind gate for existing H10 dispatch."""
import argparse
import json
from dataclasses import replace
from pathlib import Path
from alp_microclimate import wet_bulb_psychro
from alp_resource_constraints import Reservoir,Circuit,Request,dispatch,bounded
from alp_h10_ifs72_coupled_replay import endpoints,interpolate,verify_atmosphere_zip
from alp_h10_ifs72_private_replay import ATMOSPHERE_SHA,fresh_decode

HORIZON=72


def gate_request(request,samples,threshold,max_wind):
    """Three samples per hour: start, midpoint, end. No continuous guarantee."""
    if not bounded(threshold,-20,0) or not bounded(max_wind,0,100):
        raise ValueError("Invalid scenario weather limit")
    if len(samples)!=3:
        raise ValueError("Exactly three sampled instants required")
    tws=[]
    winds=[]
    for s in samples:
        if s is None:
            break
        t,td,p,w=(s.get(k) for k in ("air_c","dewpoint_c","pressure_hpa","wind_ms"))
        if not (bounded(t,-80,50) and bounded(td,-100,t)
                and bounded(p,300,1100) and bounded(w,0,100)):
            break
        tw=wet_bulb_psychro(t,td,p)
        if not bounded(tw,td-1e-8,t+1e-8):
            break
        tws.append(tw)
        winds.append(w)
    known=len(tws)==3
    warm=known and max(tws)>threshold
    windy=known and max(winds)>max_wind
    allowed=known and not warm and not windy
    status=("UNKNOWN" if not known else "WARM_AND_WIND" if warm and windy else
            "WARM" if warm else "WIND" if windy else "SAMPLED_ELIGIBLE")
    q=request if allowed else replace(request,max_flow_m3h=0.,min_flow_m3h=0.)
    return q,{"status":status,"sampled_eligible":allowed if known else None,
              "valid_samples":len(tws),"max_sampled_tw_c":max(tws) if known else None,
              "max_sampled_wind_ms":max(winds) if known else None,
              "wetbulb_samples_c":tws if known else None,"wind_samples_ms":winds if known else None,
              "requested_flow_cap_m3h":q.max_flow_m3h}


def gate_sector(sector,samples,threshold,max_wind):
    """Optional adapter to existing H10.4 target controller; no depth inferred."""
    machine,receipt=gate_request(sector.machine,samples,threshold,max_wind)
    return replace(sector,machine=machine),receipt


def sampled_hours(atm):
    result=[]
    for h in range(HORIZON):
        i=h//3*3
        a,b=atm.get(i),atm.get(i+3)
        samples=[None]*3 if a is None or b is None else [
            interpolate(a,b,(h-i+offset)/3) for offset in (0.,.5,1.)]
        result.append(samples)
    return result


def replay(atm,threshold,max_wind):
    # Explicit fixture, not Grandvalira assets. Weather gate only, no target
    # depth controller until independent depth forcing is available.
    reservoir=Reservoir(100.,120.,10.,2.,12.)
    circuit=Circuit("C",12.,100.,.75,100.)
    q=Request("A","C",10.,2.,5.,.7,0)
    hours=[]
    for h,samples in enumerate(sampled_hours(atm)):
        admitted,g=gate_request(q,samples,threshold,max_wind)
        a=dispatch(reservoir,[circuit],[admitted],100.,dt_h=1.)
        reservoir=replace(reservoir,storage_m3=a["storage_end_m3"])
        row=a["allocations"][0]
        if g["status"]!="SAMPLED_ELIGIBLE" and row["water_m3"]!=0:
            raise ArithmeticError("Weather gate bypass")
        hours.append({"start_h":h,"end_h":h+1,**g,"storage_end_m3":reservoir.storage_m3,
                      "withdrawal_m3":row["water_m3"],"deposited_kg":row["retained_kg"],
                      "loss_kg":row["loss_kg"],"energy_kwh":row["energy_kwh"],
                      "refill_m3":a["refill_m3"],"spill_m3":a["spill_m3"]})
    totals={k:sum(h[k] for h in hours) for k in ("withdrawal_m3","deposited_kg","loss_kg","energy_kwh","refill_m3","spill_m3")}
    water=100.+totals["refill_m3"]-totals["spill_m3"]-totals["withdrawal_m3"]-reservoir.storage_m3
    conversion=1000*totals["withdrawal_m3"]-totals["deposited_kg"]-totals["loss_kg"]
    if abs(water)>1e-8 or abs(conversion)>1e-6:
        raise ArithmeticError("Water or conversion closure")
    return {"threshold_c":threshold,"wind_limit_ms":max_wind,"hours":hours,"totals":totals,
            "known_hours":sum(h["sampled_eligible"] is not None for h in hours),
            "sampled_eligible_hours":sum(h["sampled_eligible"] is True for h in hours),
            "actual_running_hours_in_fixture":sum(h["withdrawal_m3"]>0 for h in hours),
            "eligible_but_resource_blocked_hours":sum(h["sampled_eligible"] is True and h["withdrawal_m3"]==0 for h in hours),
            "water_residual_m3":water,"conversion_residual_kg":conversion}


def run(archive,out):
    raw=verify_atmosphere_zip(archive,ATMOSPHERE_SHA)
    count=fresh_decode(archive,raw)
    if count!=125:
        raise ValueError("Incomplete atmospheric decode")
    atm=endpoints(json.loads(raw))
    result={"schema":"geo05-h10-native-wetbulb-gate/1","operational":False,"calibrated":False,
            "actual_production":None,"cycle_utc":"2026-12-18T06:00:00Z","native_cell":[42.5,2.],
            "archive_sha256":ATMOSPHERE_SHA,"fresh_decoded_fields":count,
            "scenarios":{f"tw={t:g};wind={w:g}":replay(atm,t,w) for t in (-2.,-4.) for w in (6.,10.)},
            "limitations":["Grid-cell interpolated T/Td/P and 10 m wind vector, not gun-height observations or terrain downscaling.",
                           "Three sampled instants per hour; not a continuous threshold guarantee, no gust or icing inference.",
                           "Thresholds and wind limits prescribed, not manufacturer curves or efficiency calibration.",
                           "Hypothetical reservoir, circuit, flow and retention; no physical local depth, target controller or production recommendation."]}
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:{x:v[x] for x in ("known_hours","sampled_eligible_hours","actual_running_hours_in_fixture",
                        "eligible_but_resource_blocked_hours","totals","water_residual_m3","conversion_residual_kg")}
                      for k,v in result["scenarios"].items()}))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.archive,a.out)
