"""H10.6 paired continuous prospective validation, experimental."""
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from alp_validation import archive, canonical, private_root, sha, stamp
import json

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


def register(root, kind, record, evidence, *, configuration=None):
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
    # A legacy forecast can still be registered without configuration bytes;
    # strict restoration below will reject it until the exact object exists.
    if configuration is not None:
        if kind != "forecast" or not isinstance(configuration, bytes) or sha(configuration)!=r.get("config_sha256"):
            raise ValueError("configuration hash mismatch")
        archive(root,configuration)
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


def restore_object(root, digest):
    """Read an exact object from the existing private content-addressed store.

    This proves local byte integrity only, not remote persistence or capture time.
    """
    if not digest_ok(digest):
        raise ValueError("invalid object digest")
    path = private_root(root) / "objects" / digest[:2] / digest
    if path.is_symlink() or path.parent.is_symlink() or path.parent.parent.is_symlink():
        raise ValueError("symlink object path")
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ValueError("missing or unreadable archive object") from exc
    if sha(raw) != digest:
        raise ValueError("archive object hash mismatch")
    return raw


def restore_receipt(root, digest):
    """Restore canonical receipt, evidence and forecast configuration.

    Reject corrupt, incomplete, noncanonical or temporally invalid local records.
    No claim is made about independently witnessed availability, evidence
    semantics, spatial representativeness, or whether the configuration produced
    the recorded forecast.
    """
    raw = restore_object(root, digest)
    try:
        receipt = json.loads(raw)
        if not isinstance(receipt, dict) or set(receipt) != {"schema", "kind", "record"}:
            raise ValueError("invalid receipt envelope")
        if receipt["schema"] != "alp-snow-validation-receipt/1" or canonical(receipt) != raw:
            raise ValueError("invalid or noncanonical receipt")
        kind, record = receipt["kind"], receipt["record"]
        if not isinstance(record, dict):
            raise ValueError("invalid receipt record")
        if kind == "forecast":
            _, _, prospective = forecast(record)
            if not prospective:
                raise ValueError("forecast not prospective by declared timestamps")
            restore_object(root, record["config_sha256"])
        elif kind == "observation":
            observation(record)
        else:
            raise ValueError("unknown receipt kind")
        restore_object(root, record["evidence_sha256"])
    except (TypeError, KeyError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid receipt record") from exc
    return {"receipt_sha256": digest, "kind": kind, "record": record,
            "local_byte_integrity_verified": True,
            "independent_prospective_time_verified": False,
            "remote_readback_verified": False,
            "spatial_support_verified": False,
            "scientific_skill_verified": False}


def audit_receipts(root, digests):
    """Fail closed on any invalid or duplicate receipt/identity.

    Return only an integrity inventory, not prospective scores. The existing
    score() is descriptive and is intentionally not called here: independently
    witnessed timestamps and spatial/evidence semantics remain separate gates.
    """
    restored, seen_digests, seen_identities = [], set(), set()
    for digest in digests:
        if not digest_ok(digest) or digest in seen_digests:
            raise ValueError("invalid or duplicate receipt digest")
        seen_digests.add(digest)
        item = restore_receipt(root, digest)
        record, kind = item["record"], item["kind"]
        key = ((kind, *forecast(record)[0], record["model"]) if kind == "forecast"
               else (kind, *observation(record)))
        if key in seen_identities:
            raise ValueError("duplicate or ambiguous receipt identity")
        seen_identities.add(key)
        restored.append(item)
    return {"schema": "alp-snow-validation-receipt-audit/1",
            "status": "LOCAL_INTEGRITY_ONLY" if restored else "EMPTY",
            "receipts": len(restored),
            "forecasts": sum(x["kind"] == "forecast" for x in restored),
            "observations": sum(x["kind"] == "observation" for x in restored),
            "items": restored,
            "local_byte_integrity_verified": bool(restored),
            "independent_prospective_time_verified": False,
            "remote_readback_verified": False,
            "spatial_support_verified": False,
            "prospective_scoring_ready": False,
            "scientific_skill_verified": False,
            "operational_release_ready": False}
