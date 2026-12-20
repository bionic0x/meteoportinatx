"""Experimental Das cold-pool diagnostics. No provider, production or ledger writes."""
from datetime import timedelta
from math import exp, sqrt
from statistics import mean, median
from alp_microclimate import finite, dew, wet_bulb_psychro

STEP = timedelta(minutes=30)
UPPER = ("Z3", "Z9", "ZD")


def detector(samples):
    """Regional contrast, not a sounding. Require four consecutive half-hours."""
    history = []
    previous = None
    for t, values in samples:
        if previous is not None and t <= previous:
            raise ValueError("non-increasing observations")
        if previous is None or t-previous != STEP:
            history.clear()
        previous = t
        if not all(finite(values.get(s)) for s in ("DP", *UPPER)):
            history.clear()
            yield t, None, None
            continue
        differences = [values[s]-values["DP"] for s in UPPER]
        delta = median(differences)
        history.append(delta)
        history = history[-4:]
        if len(history)==4 and min(history)>=2:
            state = "PERSISTENT_COLD_POOL_PROXY"
        elif delta>0:
            state = "INVERTED_CONTRAST"
        else:
            state = "NO_INVERTED_MAJORITY"
        yield t, state, delta


def features(stability, wind_ms, solar_wm2):
    """Stability proxy: upper-minus-valley temperature gradient in K/km."""
    if (not all(finite(x) for x in (stability,wind_ms,solar_wm2))
            or not 0<=wind_ms<=100 or not 0<=solar_wm2<=1600):
        return None
    calm = exp(-wind_ms/3)
    dark = exp(-solar_wm2/100)
    return (1., stability/10, calm, dark, calm*dark, max(0,stability/10)*calm*dark)


def ridge(rows):
    """Unit L2 penalty except intercept. Input pairs are feature vector and residual."""
    if not rows:
        raise ValueError("no training data")
    n = 6
    matrix = [[float(i==j and i!=0) for j in range(n)]+[0.] for i in range(n)]
    for x,y in rows:
        if not x or len(x)!=n or not all(finite(v) for v in (*x,y)) or x[0]!=1:
            raise ValueError("bad training data")
        for i in range(n):
            for j,w in enumerate((*x,y)):
                matrix[i][j] += x[i]*w
    for i in range(n):
        pivot = matrix[i][i]
        matrix[i] = [v/pivot for v in matrix[i]]
        for j in range(n):
            if j!=i:
                scale = matrix[j][i]
                matrix[j] = [a-scale*b for a,b in zip(matrix[j],matrix[i])]
    return tuple(r[-1] for r in matrix)


def fit_m3(rows, cutoff):
    """Only frozen DP forecasts with V-paired observations, never a proxy fit."""
    train, seen, episodes, days = [], set(), set(), set()
    for r in rows:
        t = r["start"]
        if (r["station"]!="DP" or r["source"]!="forecast" or t in seen
                or not r["features_received"]<=r["issued"]<t
                or not t+timedelta(hours=49)<=r["qc_received"]<cutoff):
            raise ValueError("invalid training provenance or chronology")
        seen.add(t)
        x = features(r["gradient"],r["wind_ms"],r["solar_wm2"])
        if x and r["qc"]=="V" and finite(r["target"]) and finite(r["M1"]):
            train.append((x,r["target"]-r["M1"]))
            episodes.add(r["episode"])
            days.add(t.date())
    return cutoff, episodes, ridge(train) if len(days)>=7 and len(episodes)>=3 else None


def m3(row, fit):
    cutoff, episodes, coefficients = fit
    if (row["station"]!="DP" or row["source"]!="forecast" or row["episode"] in episodes
            or not cutoff<=row["issued"]<row["start"]
            or row["features_received"]>row["issued"]):
        raise ValueError("validation overlap or unavailable features")
    x = features(row["gradient"],row["wind_ms"],row["solar_wm2"])
    if not x or coefficients is None or not finite(row["M1"]):
        return None
    return row["M1"]+sum(a*b for a,b in zip(x,coefficients))


def pressure(p0, z0, z1, t0, t1, offset_k=0):
    """Dry hypsometric approximation with a prescribed layer temperature perturbation."""
    if not all(finite(v) for v in (p0,z0,z1,t0,t1,offset_k)):
        return None
    layer = 273.15+(t0+t1)/2+offset_k
    if not (500<=p0<=1100 and 180<layer<340 and 0<=z0<=z1<=4500):
        return None
    return p0*exp(-9.80665*(z1-z0)/(287.05*layer))


def tw_range(t,rh,pressures):
    td = dew(t,rh)
    if td is None or not pressures or not all(finite(p) and 400<=p<=1100 for p in pressures):
        return None
    values = [wet_bulb_psychro(t,td,p) for p in pressures]
    return min(values),max(values)


def runs(times,flags,minimum=8):
    if len(times)!=len(flags) or minimum<1:
        raise ValueError("bad window")
    out = []
    start = None
    for i,t in enumerate(times):
        if i and t<=times[i-1]:
            raise ValueError("time order")
        if start is not None and (not flags[i] or t-times[i-1]!=STEP):
            if i-start>=minimum:
                out.append((times[start].isoformat(),(i-start)/2))
            start = None
        if flags[i] and start is None:
            start = i
    if start is not None and len(times)-start>=minimum:
        out.append((times[start].isoformat(),(len(times)-start)/2))
    return out


def windows(times,bounds,threshold):
    """All/any scenarios, never probabilities. A missing interval breaks both runs."""
    if len(times)!=len(bounds) or any(b is not None and
            (len(b)!=2 or not all(finite(x) for x in b) or b[0]>b[1]) for b in bounds):
        raise ValueError("invalid scenario envelope")
    return dict(known=sum(b is not None for b in bounds),
                all_scenarios=runs(times,[b is not None and b[1]<=threshold for b in bounds]),
                any_scenario=runs(times,[b is not None and b[0]<=threshold for b in bounds]))


def paired_errors(triples):
    """Compare two candidate values on the same finite targets."""
    common = [(y,a,b) for y,a,b in triples if all(finite(v) for v in (y,a,b))]
    def stats(e):
        return dict(mae=mean(map(abs,e)),bias=mean(e),rmse=sqrt(mean(d*d for d in e))) if e else None
    return dict(n=len(common),control=stats([a-y for y,a,b in common]),
                candidate=stats([b-y for y,a,b in common]))


def evaluate_m3(rows, fit):
    """Report support separately from fit quality. No target is used by m3()."""
    seen, pairs, groups = set(), [], {}
    for r in rows:
        estimate = m3(r,fit)
        if r["start"] in seen:
            raise ValueError("duplicate validation hour")
        seen.add(r["start"])
        target = r["target"] if (r["qc"]=="V" and
                 r["qc_received"]>=r["start"]+timedelta(hours=49)) else None
        triple = (target,r["M1"],estimate)
        pairs.append(triple)
        groups.setdefault(r["episode"],[]).append(triple)
    return dict(expected=len(rows),available=sum(finite(p[2]) for p in pairs),
                paired=paired_errors(pairs),episodes={k:paired_errors(v) for k,v in groups.items()},
                ledger_eligible=False)
