"""H10.7: dated operator declarations, exact evidence, no inferred live status."""
import hashlib
import math
from datetime import date
from collections import defaultdict
from urllib.parse import urlsplit
from alp_validation import stamp, archive, canonical
from alp_reports import HOSTS, parse
from alp_fgc_report import parse_probe

FIELDS=("km_open_declared","pistes_open_declared","lifts_running_declared",
        "depth_min_cm","depth_max_cm","quality")


def normalize(record, raw, charset="utf-8"):
    domain=record["domain"]
    url=urlsplit(record["source_url"])
    if domain not in HOSTS or url.scheme!="https" or url.hostname not in HOSTS[domain] or url.username or url.password:
        raise ValueError("unapproved operator source")
    digest=hashlib.sha256(raw).hexdigest()
    captured=stamp(record["retrieved_at"])
    if domain=="la-molina" and record.get("probe_sha256")==digest:
        verified=parse_probe(raw)
        if verified["source_url"]!=record["source_url"] or stamp(verified["retrieved_at"])!=captured:
            raise ValueError("probe identity mismatch")
        report=verified["report"]
    elif domain=="masella" and record.get("raw_sha256")==digest:
        report=parse(domain,raw.decode(charset,errors="strict"))
    else:
        raise ValueError("missing or inconsistent evidence")
    if report is None or report!=record.get("report"):
        raise ValueError("report not reproducible from evidence")
    day=report["report_date"]
    if day is not None:
        day=date.fromisoformat(day).isoformat()
    values={k:report.get(k) for k in FIELDS}
    for k,v in values.items():
        if k=="quality":
            if v is not None and (not isinstance(v,str) or not v.strip()):
                raise ValueError("invalid quality")
        elif v is not None and (type(v) not in (int,float) or not math.isfinite(v) or v<0):
            raise ValueError("invalid declaration")
    return {"schema":"alp-resort-declaration/1","domain":domain,
            "report_date":day,"retrieved_at":captured.isoformat(),
            "source_url":record["source_url"],"source_sha256":digest,
            "values":values,"semantic":"operator_declaration_not_live",
            "instrumental_measurement":False,"actual_opening":None}


def register(root,record,raw):
    row=normalize(record,raw)
    archive(root,raw)
    return archive(root,canonical(row))


def history(rows):
    """Keep every revision. Compare only consecutive dated declarations."""
    groups=defaultdict(list)
    undated=[]
    seen=set()
    for r in rows:
        if r.get("schema")!="alp-resort-declaration/1" or r.get("semantic")!="operator_declaration_not_live":
            raise ValueError("invalid normalized declaration")
        key=(r["domain"],r["retrieved_at"],r["source_sha256"])
        if key in seen:
            continue
        seen.add(key)
        if r["report_date"] is None:
            undated.append(r)
        else:
            groups[(r["domain"],r["report_date"])].append(r)
    daily=[]
    for (domain,day),versions in sorted(groups.items()):
        versions=sorted(versions,key=lambda r:stamp(r["retrieved_at"]))
        latest=versions[-1]
        conflict=len({canonical(r["values"]) for r in versions if r["retrieved_at"]==latest["retrieved_at"]})>1
        daily.append({"domain":domain,"report_date":day,"revisions":versions,
                      "selected":None if conflict else latest,"delta":None})
    previous={}
    for day in daily:
        prev=previous.get(day["domain"])
        current=day["selected"]
        if prev and current and prev["selected"] and (date.fromisoformat(day["report_date"])-date.fromisoformat(prev["report_date"])).days==1:
            a,b=prev["selected"]["values"],current["values"]
            day["delta"]={k:None if a[k] is None or b[k] is None else b[k]-a[k]
                          for k in FIELDS[:3]}
        previous[day["domain"]]=day
    return {"schema":"alp-resort-history/1","daily":daily,"undated":undated,
            "verified_live_operation":False,"calibrated":False}
