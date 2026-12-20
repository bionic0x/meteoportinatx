"""Convert hourly hypothetical dispatch to prescribed wet-snow deposition.

No observed production, actual area, density or retained snowpack attribution.
The dispatch retained_kg field describes deposition after machine losses,
not subsequent retention in the snowpack.
"""
from math import fsum, isfinite


def number(x):
    return type(x) in (int, float) and isfinite(x)


def deposition_schedule(scenario, *, area_m2, liquid_fraction, temperature_c=0.):
    """Require explicit receiving area and wet fraction, never infer either."""
    if (not all(number(x) for x in (area_m2, liquid_fraction, temperature_c))
            or area_m2 <= 0 or not 0 <= liquid_fraction < 1
            or not -50 <= temperature_c <= 0
            or (liquid_fraction > 0 and temperature_c != 0)):
        raise ValueError("invalid prescribed deposition parameters")
    hours = scenario["hours"]
    if len(hours) != 72:
        raise ValueError("complete 72-hour dispatch ledger required")
    result = []
    for h, row in enumerate(hours):
        if row["start_h"] != h or row["end_h"] != h+1:
            raise ValueError("missing, shifted or duplicate dispatch hour")
        water, mass, loss = (row[k] for k in ("withdrawal_m3", "deposited_kg", "loss_kg"))
        if not all(number(v) and v >= 0 for v in (water, mass, loss)):
            raise ValueError("invalid dispatch mass")
        if abs(1000*water-mass-loss) > 1e-6:
            raise ArithmeticError("hourly machine water conversion does not close")
        status = row["status"]
        eligible = row["sampled_eligible"]
        expected = {"SAMPLED_ELIGIBLE": True, "UNKNOWN": None,
                    "WARM": False, "WIND": False, "WARM_AND_WIND": False}
        if status not in expected or eligible is not expected[status]:
            raise ValueError("inconsistent weather gate")
        if eligible is not True and (water != 0 or mass != 0 or loss != 0):
            raise ArithmeticError("deposition bypasses weather gate")
        per_area = mass/area_m2
        if not number(per_area):
            raise ValueError("nonfinite areal mass")
        result.append({"start_h":h,"end_h":h+1,"gate_status":status,
                       "produced_mass_kg_m2":per_area,
                       "produced_temp_c":temperature_c,
                       "produced_liquid_fraction":liquid_fraction,
                       "withdrawal_m3":water,"deposited_kg":mass,"loss_kg":loss})
    totals = {k:fsum(x[k] for x in result) for k in
              ("withdrawal_m3","deposited_kg","loss_kg")}
    for k,v in totals.items():
        declared=scenario["totals"][k]
        if not number(declared) or abs(v-declared)>1e-6:
            raise ArithmeticError("dispatch total differs from hourly ledger")
    mass_area=fsum(x["produced_mass_kg_m2"] for x in result)
    if abs(mass_area*area_m2-totals["deposited_kg"])>1e-6:
        raise ArithmeticError("areal conversion does not close")
    return {"schema":"geo05-h10-prescribed-deposition/1","operational":False,
            "actual_production":None,"area_m2":area_m2,
            "liquid_fraction":liquid_fraction,"temperature_c":temperature_c,
            "weather_unknown_hours":sum(x["gate_status"]=="UNKNOWN" for x in result),
            "hours":result,"totals":{**totals,"produced_mass_kg_m2":mass_area},
            "limitations":["Uniform prescribed receiving area, not mapped gun coverage.",
                           "Unknown weather blocks dispatch; zero is a policy output, not observed production.",
                           "Deposited mass is not final retained SWE or depth."]}


def substep_input(schedule, *, start_seconds, dt_seconds):
    """Uniform hourly deposition, exact overlap with native substeps.

    Require each step to remain within one hourly ledger entry.
    The existing 120/300 s integrator satisfies this contract.
    """
    if (type(start_seconds) is not int or type(dt_seconds) is not int
            or dt_seconds not in (120,300) or start_seconds < 0
            or start_seconds % dt_seconds != 0
            or start_seconds+dt_seconds > 72*3600
            or start_seconds//3600 != (start_seconds+dt_seconds-1)//3600):
        raise ValueError("invalid hourly substep support")
    h=start_seconds//3600
    row=schedule["hours"][h]
    if row["start_h"]!=h or row["end_h"]!=h+1:
        raise ValueError("invalid deposition schedule")
    return {"produced_mass":row["produced_mass_kg_m2"]*dt_seconds/3600,
            "produced_temp":row["produced_temp_c"],
            "produced_liquid_fraction":row["produced_liquid_fraction"]}
