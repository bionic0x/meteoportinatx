"""Experimental temperature replay. Missing targets stay unknown, never score Tw."""
from collections import defaultdict
from datetime import timedelta
from statistics import median, mean
from math import sqrt
from alp_microclimate import column, interpolate, finite, field, utc
from alp_staged import SITES

H = timedelta(hours=1)
MODEL = "ecmwf_ifs025"


def observations(rows, received):
    buckets = defaultdict(list)
    for x in rows:
        if str(x["codi_variable"]) == "32" and x["codi_estacio"] in SITES:
            buckets[x["codi_estacio"], utc(x["data_lectura"])].append(x)
    valid = {}
    for station,t in buckets:
        if t.minute or t.second or t.microsecond or received < t + 49*H:
            continue
        values = []
        for stamp in (t,t+H/2):
            pair = buckets.get((station,stamp), [])
            if len(pair)!=1 or pair[0].get("codi_estat")!="V" or pair[0].get("codi_base")!="SH":
                break
            try:
                value = float(pair[0]["valor_lectura"])
            except (TypeError, KeyError, ValueError):
                break
            if not finite(value):
                break
            values.append(value)
        if len(values)==2:
            valid[station,t] = mean(values)
    return valid


def predict(row, station, received):
    """Average two instantaneous endpoints on an exact one-hour interval."""
    z = SITES[station][2]
    axis = list(map(utc,row["hourly"]["time"]))
    if row.get("utc_offset_seconds")!=0 or not finite(row.get("elevation")):
        raise ValueError("invalid cell")
    if any(b-a!=H for a,b in zip(axis,axis[1:])):
        raise ValueError("broken axis")
    result = []
    for i,t in enumerate(axis[:-1]):
        if t<=received:
            continue
        raw = [field(row,MODEL,"temperature_2m",j,len(axis),("°C","C")) for j in (i,i+1)]
        m0 = mean(raw) if all(finite(a) and -100<a<60 for a in raw) else None
        m1 = None if m0 is None else m0 - .0065*(z-row["elevation"])
        values = dict(M0=m0,M1=m1)
        cols = [column(row,MODEL,j) for j in (i,i+1)]
        for label,gap in (("M2",1500),("M2_1650",1650)):
            pts = [interpolate(c,z+2,max_gap=gap) for c in cols]
            for suffix,key in (("", "t_c"),("_Tw","tw_c")):
                values[label+suffix] = mean(p[key] for p in pts) if all(
                    p and finite(p.get(key)) for p in pts) else None
        values["reason"] = (None if values["M2_1650"] is not None else
                            "BELOW_MODEL_SURFACE" if z<row["elevation"] else "NO_VALID_BRACKET")
        result.append(dict(station=station,start=t,issued=received,**values))
    return result


def group(row):
    # Winter UTC clock proxy, not an observed inversion diagnosis.
    hour = row["start"].hour
    return row["station"], "night" if hour>=19 or hour<6 else "other"


def base(row):
    # Das uses a separate residual on M1. Never replace an unavailable M2.
    return row["M1"] if row["station"]=="DP" else row["M2_1650"]


def train(samples, cutoff, min_days=7):
    """Daily median residuals, fit only on QC observations available before cutoff."""
    residuals = defaultdict(lambda: defaultdict(list))
    seen = set()
    for x in samples:
        key = x["station"],x["start"]
        if key in seen:
            raise ValueError("duplicate training hour")
        seen.add(key)
        if not (x["issued"]<x["start"] and x["start"]+49*H<=x["qc_received"]<cutoff):
            raise ValueError("training leakage")
        if finite(x["target"]) and finite(base(x)):
            residuals[group(x)][x["start"].date()].append(x["target"]-base(x))
    return cutoff,{g:median(median(v) for v in days.values())
                   for g,days in residuals.items() if len(days)>=min_days}


def evaluate(samples, fit):
    cutoff,adjustments = fit
    results = {}
    seen = set()
    for row in samples:
        key = row["station"],row["start"]
        if key in seen or not cutoff<=row["issued"]<row["start"]:
            raise ValueError("duplicate or nonprospective validation")
        seen.add(key)
        if finite(row["target"]) and row["qc_received"]<row["start"]+49*H:
            raise ValueError("immature target")
        adj = adjustments.get(group(row))
        m3 = base(row)+adj if finite(base(row)) and finite(adj) else None
        results[key] = dict(row,M3=m3)
    def score(names, population=None):
        population = results.values() if population is None else population
        rows = [r for r in population if finite(r["target"]) and all(finite(r[k]) for k in names)]
        metrics = {}
        for k in names:
            errors = [r[k]-r["target"] for r in rows]
            metrics[k] = (dict(mae=mean(map(abs,errors)), bias=mean(errors),
                               rmse=sqrt(mean(x*x for x in errors))) if errors else None)
        return dict(n=len(rows),metrics=metrics)
    def support(rows):
        # Coverage uses all eligible forecasts, errors only validated observations.
        return dict(expected=len(rows),observed=sum(finite(r["target"]) for r in rows),
                    available={k:sum(finite(r[k]) for r in rows)
                               for k in ("M0","M1","M2","M2_1650","M3")},
                    strict_and_shadow=score(["M0","M1","M2","M2_1650"],rows),
                    recovered=score(["M0","M1","M2_1650"],
                                    [r for r in rows if not finite(r["M2"])]),
                    rejected_baseline=score(["M0","M1"],
                                            [r for r in rows if not finite(r["M2_1650"])]),
                    complete=score(["M0","M1","M2","M2_1650","M3"],rows))
    strata = defaultdict(list)
    for r in results.values():
        strata[group(r)].append(r)
    return dict(common_support=support(list(results.values())),
                station_period={station+"_"+period:support(rows)
                                for (station,period),rows in sorted(strata.items())},
                expected=len(results), baseline=score(["M0","M1"]),
                strict=score(["M0","M1","M2"]),shadow=score(["M0","M1","M2_1650"]),
                all_methods=score(["M0","M1","M2_1650","M3"]),
                das=score_das(results),observed_tw="UNKNOWN_PRESSURE_REFERENCE",
                ledger_eligible=False)


def score_das(results):
    rows = [r for r in results.values() if r["station"]=="DP"
            and all(finite(r[k]) for k in ("target","M0","M1","M3"))]
    return dict(n=len(rows),mae={k:mean(abs(r[k]-r["target"]) for r in rows) if rows else None
                                 for k in ("M0","M1","M3")})
