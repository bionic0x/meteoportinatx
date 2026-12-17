"""H10.6 paired continuous prospective validation, experimental."""
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from alp_validation import archive, canonical, sha, stamp

UNITS = {"depth": "cm", "swe": "mm"}


def finite(v):
    return type(v) in (float, int) and math.isfinite(v)


def digest_ok(v):
    return isinstance(v, str) and len(v)==64 and all(c in "0123456789abcdef" for c in v)


def identity(r):
    for k in ("domain", "sample_id", "event_id", "target"):
        if not isinstance(r.get(k), str) or not r[k]:
            raise ValueError("missing identity")
    if UNITS.get(r["target"]) != r.get("unit"):
        raise ValueError("invalid target or unit")
    return (r["domain"], r["sample_id"], r["event_id"], r["target"],
            stamp(r["valid_at"]).isoformat())


def forecast(r):
    key = identity(r)
    if r.get("model") not in ("H9", "H10") or not finite(r.get("value")) or r["value"]<0:
        raise ValueError("invalid model or prediction")
    if not digest_ok(r.get("evidence_sha256")) or not digest_ok(r.get("config_sha256")):
        raise ValueError("missing lineage")
    issue, captured, valid = (stamp(r[k]) for k in ("issued_at","captured_at","valid_at"))
    if issue>captured or issue>=valid:
        raise ValueError("invalid issue")
    hours = (valid-issue).total_seconds()/3600
    if hours not in (24,48,72):
        raise ValueError("unsupported lead")
    interval = r.get("interval")
    if interval is not None:
        if not isinstance(interval,list) or len(interval)!=2 or not all(finite(x) for x in interval) or not 0<=interval[0]<=r["value"]<=interval[1]:
            raise ValueError("invalid prediction interval")
    return (*key, issue.isoformat()), hours, captured<valid


def observation(r):
    key = identity(r)
    if not finite(r.get("value")) or r["value"]<0 or r.get("qc")!="PASS":
        raise ValueError("invalid measured value or QC")
    if r.get("kind")!="instrumental" or not digest_ok(r.get("evidence_sha256")):
        raise ValueError("instrumental evidence required")
    if not isinstance(r.get("source"),str) or not r["source"].strip():
        raise ValueError("missing source")
    if not finite(r.get("uncertainty")) or r["uncertainty"]<0:
        raise ValueError("missing measurement uncertainty")
    if not stamp(r["valid_at"])<=stamp(r["available_at"])<=stamp(r["captured_at"]):
        raise ValueError("invalid observation availability")
    return key


def register(root, kind, record, evidence):
    """Archive exact evidence and local-clock receipt, not external notarization."""
    if sha(evidence)!=record.get("evidence_sha256"):
        raise ValueError("evidence hash mismatch")
    r={**record,"captured_at":datetime.now(timezone.utc).isoformat()}
    if kind=="forecast":
        _,_,prospective=forecast(r)
        if not prospective:
            raise ValueError("forecast not prospective")
    elif kind=="observation":
        observation(r)
    else:
        raise ValueError("unknown kind")
    archive(root,evidence)
    return archive(root,canonical({"schema":"alp-snow-validation-receipt/1","kind":kind,"record":r}))


def score(forecasts, observations):
    labels=defaultdict(list)
    for o in observations:
        labels[observation(o)].append(o)
    groups=defaultdict(dict)
    exclusions=Counter()
    for f in forecasts:
        key,h,prospective=forecast(f)
        if not prospective:
            exclusions["not_prospective"]+=1
            continue
        if f["model"] in groups[key]:
            raise ValueError("duplicate model forecast")
        groups[key][f["model"]]=f
    pairs=[]
    for key,models in sorted(groups.items()):
        if set(models)!={"H9","H10"}:
            exclusions["missing_comparator"]+=1
            continue
        candidates=labels.get(key[:-1],[])
        if len(candidates)!=1:
            exclusions["missing_observation" if not candidates else "ambiguous_observation"]+=1
            continue
        o=candidates[0]
        if any(stamp(f["captured_at"])>=stamp(o["available_at"]) for f in models.values()):
            exclusions["observation_already_available"]+=1
            continue
        h=int((stamp(o["valid_at"])-stamp(key[-1])).total_seconds()/3600)
        pairs.append({"key":list(key),"lead_h":h,"target":o["target"],"unit":o["unit"],
                      "observation":o["value"],"uncertainty":o["uncertainty"],
                      "observation_sha256":o["evidence_sha256"],"models":{
                          m:{"error":f["value"]-o["value"],"interval":f.get("interval"),
                             "evidence_sha256":f["evidence_sha256"],"config_sha256":f["config_sha256"]}
                          for m,f in models.items()}})
    strata=defaultdict(list)
    for p in pairs:
        strata[(p["target"],p["lead_h"])].append(p)
    summaries=[]
    for (target,h),rows in sorted(strata.items()):
        metrics={}
        for m in ("H9","H10"):
            errors=[p["models"][m]["error"] for p in rows]
            intervals=[(p["models"][m]["interval"],p["observation"]) for p in rows if p["models"][m]["interval"] is not None]
            metrics[m]={"mae":sum(map(abs,errors))/len(errors),
                        "rmse":math.sqrt(sum(e*e for e in errors)/len(errors)),
                        "bias":sum(errors)/len(errors),"interval_n":len(intervals),
                        "empirical_coverage":sum(a<=v<=b for (a,b),v in intervals)/len(intervals) if intervals else None}
        summaries.append({"target":target,"unit":UNITS[target],"lead_h":h,"n":len(rows),
                          "distinct_events":len({p["key"][2] for p in rows}),
                          "models":metrics,"delta_mae_h10_minus_h9":metrics["H10"]["mae"]-metrics["H9"]["mae"]})
    return {"schema":"alp-snow-validation/1","pairs":len(pairs),"exclusions":dict(exclusions),
            "strata":summaries,"paired_records":pairs,"scientific_skill_verified":False,
            "receipt_authentication_verified":False,"calibration_status":"NOT_ESTABLISHED"}
