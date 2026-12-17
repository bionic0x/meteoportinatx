"""Proper scores on complete, matched ensemble samples. No automatic calibration."""
import math


def finite(x):
    return type(x) in (int,float) and math.isfinite(x)


def crps(members, observed):
    if not members or not finite(observed) or not all(finite(x) for x in members):
        raise ValueError("complete finite sample required")
    x=sorted(members)
    n=len(x)
    return sum(abs(v-observed) for v in x)/n - sum((2*i-n+1)*v for i,v in enumerate(x))/(n*n)


def probability(members,threshold):
    if not members or not finite(threshold) or not all(finite(x) for x in members):
        raise ValueError("complete finite sample required")
    return sum(x>=threshold for x in members)/len(members)


def brier(p,o):
    if not finite(p) or not 0<=p<=1 or type(o) is not bool:
        raise ValueError("invalid probability/outcome")
    return (p-int(o))**2


def scores(rows,threshold,expected_members):
    """Caller must provide one verified common-sample stratum, unique matched IDs.
    A reference is optional; BSS uses only identical reference-bearing rows.
    No certification: sample independence and provenance belong to the caller.
    """
    if type(expected_members) is not int or expected_members<2:
        raise ValueError("invalid roster size")
    if len({r["pair_id"] for r in rows})!=len(rows):
        raise ValueError("duplicate match")
    cs=[];bs=[];ref=[];common=[]
    for r in rows:
        x=r["members"];y=r["observed"]
        if len(x)!=expected_members or not finite(y):
            raise ValueError("incomplete sample")
        cs.append(crps(x,y))
        val=brier(probability(x,threshold),y>=threshold)
        bs.append(val)
        if r.get("reference_probability") is not None:
            ref.append(brier(r["reference_probability"],y>=threshold));common.append(val)
    mean=lambda x:sum(x)/len(x) if x else None
    b0=mean(ref);b1=mean(common)
    return {"n":len(rows),"CRPS":mean(cs),"Brier":mean(bs),"n_reference_common":len(ref),
            "Brier_common":b1,"Brier_reference":b0,"BSS":1-b1/b0 if b0 else None,
            "meteorological_skill_verified":False}
