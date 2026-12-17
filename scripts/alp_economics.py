#!/usr/bin/env python3
"""Compare explicit ski itineraries, not live tariff quotes or weather forecasts."""
import argparse
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path


def money(v):
    if type(v) not in (int,float,str):
        raise ValueError("invalid cost")
    try:
        d=Decimal(str(v))
    except InvalidOperation as exc:
        raise ValueError("invalid cost") from exc
    if not d.is_finite() or d<0:
        raise ValueError("invalid cost")
    return d


def rounded(d):
    return float(d.quantize(Decimal("0.01")))


def evaluate(plan):
    """Price the same explicitly scheduled visits; no implicit pass eligibility."""
    visits=plan["visits"]
    if not visits:
        raise ValueError("empty itinerary")
    dates=[date.fromisoformat(v["date"]) for v in visits]
    if len(set(dates))!=len(dates):
        raise ValueError("one ski visit per day")
    pass_cost=money(plan["pass_cost_eur"])
    travel=Decimal(0)
    tickets=Decimal(0)
    missing_price=missing_access=missing_travel=missing_km=0
    known_km=Decimal(0)
    for v in visits:
        if v.get("ticket_eur") is None:
            missing_price+=1
        else:
            tickets+=money(v["ticket_eur"])
        if v.get("pass_eligible") is not True:
            if v.get("pass_eligible") is False and v.get("ticket_eur") is not None:
                pass_cost+=money(v["ticket_eur"])
            else:
                missing_access+=1
        else:
            if v.get("pass_surcharge_eur") is None:
                missing_access+=1
            else:
                pass_cost+=money(v["pass_surcharge_eur"])
        fields=[v.get(k) for k in ("roundtrip_km","litres_per_100km","fuel_eur_l","tolls_eur","parking_eur")]
        if any(x is None for x in fields):
            missing_travel+=1
        else:
            km,l,f,t,p=map(money,fields)
            travel+=km*l*f/100+t+p
        if v.get("available_km") is None:
            missing_km+=1
        else:
            k=money(v["available_km"])
            if v.get("nominal_km") is not None and k>money(v["nominal_km"]):
                raise ValueError("available km exceeds nominal")
            if v.get("availability_basis") not in ("operator_snapshot","hypothesis"):
                raise ValueError("availability basis required")
            known_km+=k
    n=len(visits)
    daily=None if missing_price else tickets
    alternative=None if missing_access else pass_cost
    total_day=None if daily is None or missing_travel else daily+travel
    total_pass=None if alternative is None or missing_travel else alternative+travel
    return {"days_planned":n,"day_tickets_eur":None if daily is None else rounded(daily),
            "pass_and_supplements_eur":None if alternative is None else rounded(alternative),
            "travel_eur":None if missing_travel else rounded(travel),
            "daily_total_eur":None if total_day is None else rounded(total_day),
            "pass_total_eur":None if total_pass is None else rounded(total_pass),
            "pass_savings_eur":None if daily is None or alternative is None else rounded(daily-alternative),
            "daily_cost_per_visit_eur":None if total_day is None else rounded(total_day/n),
            "pass_cost_per_visit_eur":None if total_pass is None else rounded(total_pass/n),
            "known_available_km_days":float(known_km),"missing_availability_days":missing_km,
            "daily_eur_per_available_km_day":None if total_day is None or missing_km or not known_km else rounded(total_day/known_km),
            "pass_eur_per_available_km_day":None if total_pass is None or missing_km or not known_km else rounded(total_pass/known_km),
            "missing_ticket_days":missing_price,"missing_entitlement_days":missing_access,
            "missing_transport_days":missing_travel,
            "warning":"Caller-supplied scenario; available km-days are not distance skied. No live entitlement or forecast."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    result=evaluate(json.loads(a.input.read_bytes()))
    s=json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+"\n"
    if a.out:
        a.out.parent.mkdir(parents=True,exist_ok=True)
        a.out.write_text(s,encoding="utf-8")
    print(s,end="")


if __name__=="__main__":
    main()
