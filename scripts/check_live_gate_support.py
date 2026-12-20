"""Read-only public gate evidence, distinct from deployment and skill."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.error import HTTPError
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import nowcast_shared as shared  # noqa: E402
from check_release_candidate import pages_get  # noqa: E402
from check_backend_public_contract import get as backend_get  # noqa: E402
from portinatx_degen import coastal_coverage  # noqa: E402
import pirineo_meta as meta  # noqa: E402


def meta_report(doc):
    roster = set(meta.ENSEMBLES) | set(meta.DETERMINISTIC)
    expected = len(meta.STATIONS)*2*meta.HORIZON
    fields = ("snowfall","precipitation","wet_bulb")
    sources = doc.get("sources") or {}
    models = {}
    for model in sorted(roster):
        row = sources.get(model,{})
        support = row.get("daily_support")
        result = {"source_state":row.get("state","UNKNOWN"),"reason":row.get("reason"),
                  "support_present":False}
        models[model] = result
        if not isinstance(support,dict) or support.get("schema")!="meta-daily-support/1":
            continue
        count = support.get("usable_point_days")
        rows = support.get("fields") or {}
        if (support.get("expected_point_days")!=expected or type(count) is not int
                or not 0<=count<=expected or set(rows)!=set(fields)):
            continue
        valid = {}
        for key in fields:
            item = rows[key]
            n = item.get("valid_point_days")
            if type(n) is not int or not 0<=n<=expected or item.get("expected_point_days")!=expected:
                break
            state = "UNKNOWN" if n==0 else "VALID" if n==expected else "DEGRADED"
            if item.get("state")!=state:
                break
            valid[key] = {"valid":n,"expected":expected,"state":state}
        if len(valid)!=len(fields):
            continue
        numbers = [x["valid"] for x in valid.values()]
        if not max(numbers)<=count<=min(expected,sum(numbers)):
            continue
        if row.get("state")!=("OK" if count else "UNKNOWN"):
            continue
        result.update(support_present=True,usable_point_days=count,fields=valid,
                      state=support.get("state"))
    return {"expected_point_days_per_field":expected,"models":models,
            "reported_models":sum(v["support_present"] for v in models.values()),
            "expected_models":len(roster)}


def after(issued,cut):
    try:
        return shared.issue_time(issued)>=cut
    except (TypeError,ValueError):
        return False


def probe(cut,now=None):
    now = now or datetime.now(timezone.utc)
    result = {"schema":"meteo-live-gates/1","checked_at":now.isoformat(),
              "not_before":cut.isoformat(),"origins":{},"scientific_skill_verified":False}
    for name,loader in (("Pages",shared.pages),("Render",shared.render)):
        row = {"coast":{"state":"UNKNOWN"},"mountain":{"state":"UNKNOWN"}}
        result["origins"][name] = row
        try:
            if name=="Pages":
                core = shared.read_json(pages_get("portinatx/api/core.json"))
            else:
                core,_ = backend_get("/v1/portinatx/api/core.json")
            report = coastal_coverage(core)
            issued = core.get("issued")
            age = (now-shared.issue_time(issued)).total_seconds()
            row["coast"] = {"issued":issued,"age_seconds":round(age),
                            "post_change":after(issued,cut),"fresh":-360<=age<=3600,
                            "producer_matches":core.get("coastal_coverage")==report,
                            "coverage":report}
        except HTTPError as exc:
            row["coast"].update(error_type="HTTPError",http_status=exc.code)
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            row["coast"]["error_type"] = type(exc).__name__
        try:
            packet = loader(now=now)
            core = shared.read_json(packet.parts["core"])
            extended = shared.read_json(packet.parts["extended"])
            report = shared.mountain_coverage(core)
            row["mountain"] = {"issued":packet.issued,"generation":packet.generation,
                               "post_change":after(packet.issued,cut),
                               "producer_matches":core.get("point_coverage")==report,
                               "coverage":report,"meta_issued":extended.get("issued_utc"),
                               "meta_post_change":after(extended.get("issued_utc"),cut),
                               "meta":meta_report(extended)}
        except HTTPError as exc:
            row["mountain"].update(error_type="HTTPError",http_status=exc.code)
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            row["mountain"]["error_type"] = type(exc).__name__
    for row in result["origins"].values():
        c,m = row["coast"],row["mountain"]
        support = m.get("meta",{})
        row["post_change_gate_evidence"] = bool(c.get("post_change") and c.get("fresh")
            and c.get("producer_matches") and c.get("coverage",{}).get("publishable")
            and m.get("post_change") and m.get("producer_matches")
            and m.get("coverage",{}).get("usable_points")
            and m.get("meta_post_change") and support.get("reported_models")==support.get("expected_models")
            and support.get("reported_models",0)>0)
    result["both_post_change_gate_evidence"] = all(r["post_change_gate_evidence"] for r in result["origins"].values())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--not-before",required=True)
    parser.add_argument("--strict",action="store_true")
    args = parser.parse_args()
    cut = shared.issue_time(args.not_before)
    result = probe(cut)
    print(json.dumps(result,sort_keys=True,allow_nan=False))
    return int(args.strict and not result["both_post_change_gate_evidence"])


if __name__=="__main__":
    raise SystemExit(main())
