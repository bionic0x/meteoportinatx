"""H10.8: bounded ten-day itinerary comparison with explicit evidence and preferences."""
from datetime import date,timedelta
from itertools import product
from decimal import Decimal
from alp_economics import money,evaluate


def optimize(spec):
    start=date.fromisoformat(spec["start_date"])
    days=spec["days"]
    n=spec["visits_required"]
    if type(days) is not int or type(n) is not int or not 1<=n<=days<=10:
        raise ValueError("invalid horizon or visit count")
    dates={(start+timedelta(days=i)).isoformat() for i in range(days)}
    budget=money(spec["budget_eur"])
    pass_cost=money(spec["pass_cost_eur"])
    mode=spec["pricing_mode"]
    if mode not in ("daily","owned_pass","buy_pass"):
        raise ValueError("unknown pricing mode")
    weights={k:money(spec["weights"][k]) for k in ("km","quality","risk","travel_hours")}
    if not any(weights.values()):
        raise ValueError("empty utility")
    groups={d:[] for d in sorted(dates)}
    seen=set()
    excluded=[]
    for row in spec["candidates"]:
        key=(row["date"],row["domain"])
        if key in seen or key[0] not in dates or not isinstance(key[1],str) or not key[1]:
            raise ValueError("invalid or duplicate candidate")
        seen.add(key)
        fields=("available_km","quality_score","risk_score","travel_hours","roundtrip_km",
                "litres_per_100km","fuel_eur_l","tolls_eur","parking_eur")
        if any(row.get(k) is None for k in fields):
            excluded.append([*key,"UNKNOWN_INPUT"])
            continue
        if row.get("availability_basis")!="hypothesis" or row.get("quality_basis")!="hypothesis" or row.get("risk_basis")!="hypothesis":
            raise ValueError("future calendar accepts explicit scenarios only")
        if not 0<=money(row["quality_score"])<=1 or not 0<=money(row["risk_score"])<=1:
            raise ValueError("quality/risk outside 0..1")
        if row.get("nominal_km") is not None and money(row["available_km"])>money(row["nominal_km"]):
            raise ValueError("available km exceeds nominal")
        travel=money(row["roundtrip_km"])*money(row["litres_per_100km"])*money(row["fuel_eur_l"])/100+money(row["tolls_eur"])+money(row["parking_eur"])
        if mode=="daily" or row.get("pass_eligible") is False:
            ticket=row.get("ticket_eur")
        elif row.get("pass_eligible") is True:
            ticket=row.get("pass_surcharge_eur")
        else:
            ticket=None
        if ticket is None:
            excluded.append([*key,"UNKNOWN_ENTITLEMENT_OR_PRICE"])
            continue
        cost=travel+money(ticket)
        utility=weights["km"]*money(row["available_km"])+weights["quality"]*money(row["quality_score"])-weights["risk"]*money(row["risk_score"])-weights["travel_hours"]*money(row["travel_hours"])
        groups[key[0]].append((row,cost,utility))
    fixed=pass_cost if mode=="buy_pass" else Decimal(0)
    # Exact dynamic enumeration for small candidate sets, explicit truncation.
    limit=spec.get("max_nodes",200000)
    if type(limit) is not int or not 1<=limit<=1000000:
        raise ValueError("invalid search limit")
    nodes=0
    truncated=False
    best=None
    ordered=list(groups.values())
    def search(i,chosen,cost,utility):
        nonlocal nodes,truncated,best
        if nodes>=limit:
            truncated=True
            return
        nodes+=1
        if cost>budget or len(chosen)>n or len(chosen)+days-i<n:
            return
        if i==days:
            score=(utility,-cost)
            if len(chosen)==n and (best is None or score>best[0]):
                best=(score,chosen,cost)
            return
        search(i+1,chosen,cost,utility)
        for row,c,u in ordered[i]:
            if truncated:
                break
            search(i+1,chosen+[row],cost+c,utility+u)
    search(0,[],fixed,Decimal(0))
    result=None
    if best:
        _,visits,cost=best
        comparison=evaluate({"pass_cost_eur":0 if mode=="owned_pass" else float(pass_cost),"visits":visits})
        result={"visits":visits,"total_eur":float(cost),"utility":float(best[0][0]),
                "cost_comparison":comparison}
    return {"schema":"alp-ski-calendar/1","status":"SEARCH_LIMIT" if truncated else "EXACT_SCENARIO_OPTIMUM" if best else "NO_FEASIBLE_CALENDAR",
            "pricing_mode":mode,"nodes":nodes,"excluded":excluded,"solution":result,
            "actual_availability":None,"live_tariffs":False,"calibrated":False}
