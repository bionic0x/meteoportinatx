"""A1.5: descriptive evaluation of one frozen experimental matching snapshot.

No cross-snapshot pooling, calibration, independence or certified skill claim.
No fabricated climatology, persistence, ensemble or probability baselines.
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timedelta

VARIANTS = {"ALIGNED": ("raw_provider", "provider_downscaled"),
            "RESIDUAL_C": ("raw_provider", "provider_downscaled", "system_experimental_c")}
RR_THRESHOLDS = (1.0, 5.0)  # mm per preceding hour, exploratory only
SCHEMA = 1


def utc(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.utcoffset() != timedelta(0):
        raise ValueError("UTC required")
    return t


def finite(v):
    return type(v) in (float, int) and math.isfinite(v)


def lead_bin(h):
    if not finite(h) or h < 0:
        raise ValueError("invalid lead")
    return next((f"{a}-{b}h" for a,b in ((0,6),(6,12),(12,24),(24,48),(48,72)) if a <= h < b), "72h+")


def ratio(a,b):
    return a/b if b else None


def amount(rows, variant):
    errors=[r["variants"][variant]-r["observation"]["value"] for r in rows]
    n=len(errors)
    return {"n":n,"mae":sum(map(abs,errors))/n,"bias":sum(errors)/n,
            "rmse":math.sqrt(sum(e*e for e in errors)/n)}


def contingency(rows,variant,threshold):
    tp=fp=fn=tn=0
    for r in rows:
        a=r["variants"][variant]>=threshold
        b=r["observation"]["value"]>=threshold
        if a and b: tp+=1
        elif a: fp+=1
        elif b: fn+=1
        else: tn+=1
    return {"threshold_mm_h":threshold,"TP":tp,"FP":fp,"FN":fn,"TN":tn,
            "POD":ratio(tp,tp+fn),"FAR":ratio(fp,tp+fp),"CSI":ratio(tp,tp+fp+fn)}


def validate_row(r,asof):
    a,b=utc(r["valid_from"]),utc(r["valid_to"])
    run,cut,published=map(utc,(r["run_requested_at"],r["cutoff_at"],r["published_at"]))
    if not run<=cut<=published<a or b-a!=timedelta(hours=1) or b>asof-timedelta(hours=48):
        raise ValueError("ineligible chronology")
    h=(a-run).total_seconds()/3600
    if r["lead_hours"]!=h or r["variable"] not in ("temperature_c","precipitation_mm"):
        raise ValueError("ineligible lead/variable")
    track=r["track"]
    if track not in VARIANTS or set(r["variants"])!=set(VARIANTS[track]):
        raise ValueError("noncommon variant sample")
    if track=="RESIDUAL_C" and (r["model"]!="ecmwf_ifs025" or r["variable"]!="precipitation_mm"):
        raise ValueError("residual C only for IFS precipitation")
    o=r["observation"]
    values=[o["value"],*r["variants"].values()]
    if o["qc"] not in ("0","1") or not all(finite(v) for v in values):
        raise ValueError("invalid observation or forecast")
    if r["variable"]=="precipitation_mm" and any(v<0 for v in values):
        raise ValueError("negative precipitation")
    if "persistence" in r:
        ref=r["persistence"]
        end,acq,pub,freeze=map(utc,(ref["source_valid_to"],ref["source_acquired_at"],ref["source_published_at"],ref["frozen_at"]))
        if not end<=acq<=pub<freeze<=cut or freeze-end>timedelta(hours=48) or ref["qc"] not in ("0","1") or not finite(ref["value"]) or (r["variable"]=="precipitation_mm" and ref["value"]<0):
            raise ValueError("invalid prospective persistence reference")
    return h


def score_group(rows):
    variants=VARIANTS[rows[0]["track"]]
    metrics={v:amount(rows,v) for v in variants}
    comparisons=[]
    for base,candidate in (("raw_provider","provider_downscaled"),
                           ("raw_provider","system_experimental_c"),
                           ("provider_downscaled","system_experimental_c")):
        if candidate not in metrics:
            continue
        a,b=metrics[base]["mae"],metrics[candidate]["mae"]
        comparisons.append({"reference_variant":base,"candidate_variant":candidate,
                            "n_common":len(rows),"mae_reduction":a-b,
                            "relative_mae_reduction":ratio(a-b,a)})
    if rows[0]["variable"]=="precipitation_mm":
        for v in variants:
            metrics[v]["events"]=[contingency(rows,v,t) for t in RR_THRESHOLDS]
    refrows=[r for r in rows if "persistence" in r]
    reference={}
    if refrows:
        # Compare on the exact reference-bearing subset, not the entire group.
        baseline=sum(abs(r["persistence"]["value"]-r["observation"]["value"]) for r in refrows)/len(refrows)
        reference={"persistence":{"n_common":len(refrows),"mae":baseline,"comparisons":[{"variant":v,"mae":amount(refrows,v)["mae"],"mae_reduction":baseline-amount(refrows,v)["mae"],"relative_mae_reduction":ratio(baseline-amount(refrows,v)["mae"],baseline)} for v in variants]}}
    return {"n_windows":len(rows),
            "n_unique_observation_windows":len({(r["station_id"],r["variable"],r["valid_from"],r["valid_to"]) for r in rows}),
            "n_distinct_runs":len({r["run_requested_at"] for r in rows}),
            "n_utc_days":len({r["valid_from"][:10] for r in rows}),
            "variants":metrics,"paired_comparisons":comparisons,**reference}


def score(snapshot):
    if snapshot["kind"]!="A1_EXPERIMENTAL_MATCH_SNAPSHOT" or snapshot["campaign_started"] or snapshot["official_ledger_records"]!=0:
        raise ValueError("not an experimental match snapshot")
    asof=utc(snapshot["as_of"])
    groups=defaultdict(list)
    ids=set()
    identities=set()
    observed={}
    for r in snapshot["pairs"]:
        h=validate_row(r,asof)
        key=(r["model"],r["track"],r["station_id"],r["run_requested_at"],r["variable"],r["valid_from"],r["valid_to"])
        if r["pair_id"] in ids or key in identities:
            raise ValueError("duplicate forecast identity")
        ids.add(r["pair_id"]);identities.add(key)
        okey=(r["station_id"],r["variable"],r["valid_from"],r["valid_to"])
        signature=(r["observation"]["value"],r["observation"]["qc"],r["observation"]["row_sha256"])
        if okey in observed and observed[okey]!=signature:
            raise ValueError("inconsistent observation revision within snapshot")
        observed[okey]=signature
        groups[(r["model"],r["track"],r["variable"],r["station_id"],lead_bin(h))].append(r)
    if snapshot["counts"].get("MATCHED_EXPERIMENTAL",0)!=len(ids):
        raise ValueError("match count mismatch")
    entries=[]
    for (model,track,var,station,lead),rows in sorted(groups.items()):
        entries.append({"model":model,"track":track,"variable":var,"station_id":station,
                        "lead_bin":lead,**score_group(rows)})
    return {"kind":"A1_EXPERIMENTAL_SCORE_SNAPSHOT","schema":SCHEMA,"as_of":snapshot["as_of"],
            "status":"DESCRIPTIVE_UNCALIBRATED" if ids else "NO_MATURE_MATCHES",
            "matched_windows":len(ids),"unique_observation_windows":len(observed),
            "matching_counts":snapshot["counts"],"groups":entries,
            "probabilistic_metrics":{"CRPS":None,"Brier":None,"BSS":None,"reason":"NO_VALID_PROBABILITIES_OR_ENSEMBLES"},
            "baseline_status":("PERSISTENCE_FROZEN_ON_SUBSET_CLIMATOLOGY_PENDING" if any("persistence" in r for r in snapshot["pairs"]) else "PERSISTENCE_AND_CLIMATOLOGY_NOT_FROZEN_AT_ISSUE"),
            "independent_events":None,"meteorological_skill_verified":False,
            "campaign_started":False,"official_ledger_records":0,
            "note":"One rolling snapshot only; hours/runs are dependent. Variant differences are descriptive, not skill. No weight updates."}
