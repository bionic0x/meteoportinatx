#!/usr/bin/env python3
"""Extract explicit adjacent label/value pairs from a public rendered FGC probe."""
import argparse
import hashlib
import json
import re
from datetime import datetime, date
from zoneinfo import ZoneInfo
from pathlib import Path

URL="https://pirineu365.cat/es/lamolina/en-directo/infonieve/"


def adjacent(snippets,label,pattern,convert):
    values=set()
    for snippet in snippets:
        tokens=[x.strip() for x in snippet.split("|")]
        for a,b in zip(tokens,tokens[1:]):
            if a.casefold()!=label.casefold():
                continue
            m=re.fullmatch(pattern,b,re.I)
            if m:
                values.add(convert(m))
    return next(iter(values)) if len(values)==1 else None


def ratio(m):
    a,b=(float(x.replace(",",".")) for x in m.groups())
    return (a,b) if 0<=a<=b and b>0 else None


def explicit_report_date(snippets, retrieved):
    """Use only the operator's adjacent Actualizado label, never retrieval day.

    Accept unambiguous full numeric dates. Do not infer the year or time zone
    from a time-only label. Conflicting, malformed, future or absent dates
    remain unknown. This is diagnostic evidence, not a publication gate.
    """
    dates = set()
    for snippet in snippets:
        tokens = [x.strip() for x in snippet.split("|")]
        for label, value in zip(tokens, tokens[1:]):
            if label.rstrip(":").casefold() != "actualizado":
                continue
            if value in ("-", "–", "—", ""):
                continue
            try:
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                    day = date.fromisoformat(value)
                elif re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", value):
                    d, m, y = map(int, value.split("/"))
                    day = date(y, m, d)
                else:
                    return None
            except ValueError:
                return None
            dates.add(day)
    if len(dates) != 1:
        return None
    day = dates.pop()
    if day > retrieved.astimezone(ZoneInfo("Europe/Madrid")).date():
        return None
    return day.isoformat()


def parse_probe(raw):
    p=json.loads(raw)
    if p.get("url")!=URL or p.get("semantic")!="diagnostic_only_not_parsed":
        raise ValueError("invalid probe identity")
    retrieved=datetime.fromisoformat(p["retrieved_at"].replace("Z","+00:00"))
    if retrieved.tzinfo is None:
        raise ValueError("timezone required")
    snippets=p["public_report_snippets"]
    if not isinstance(snippets,list) or not all(isinstance(s,str) for s in snippets):
        raise ValueError("invalid probe snippets")
    record={"domain":"la-molina","source_url":URL,"retrieved_at":p["retrieved_at"],
            "probe_sha256":hashlib.sha256(raw).hexdigest(),"state":"not_parsed","report":None,
            "operator_observed_at":None}
    if p.get("http_status")!=200:
        return record
    pairs={}
    for key,label in (("pistes","Pistas"),("km","Km esquiables"),("lifts","Remontes")):
        pairs[key]=adjacent(snippets,label,r"(\d+(?:[,.]\d+)?)\s*/\s*(\d+(?:[,.]\d+)?)",ratio)
    if any(v is None for v in pairs.values()):
        return record
    if any(not x.is_integer() for k in ("pistes","lifts") for x in pairs[k]):
        return record
    depth=adjacent(snippets,"ESPESOR DE NIEVE",r"(\d+)\s*cm\s*m[ií]n\s*[-–]\s*(\d+)\s*cm\s*m[aàá]x",
                   lambda m:tuple(map(int,m.groups())))
    if depth and depth[0]>depth[1]:
        depth=None
    quality=adjacent(snippets,"CALIDAD DE LA NIEVE",r"(Dura)",lambda m:"hard")
    report_date=explicit_report_date(snippets,retrieved)
    record["state"]="rendered_declaration_dated" if report_date else "rendered_declaration_undated"
    record["report_date_matches_local_day"]=(
        report_date == retrieved.astimezone(ZoneInfo("Europe/Madrid")).date().isoformat()
        if report_date else None)
    record["report"]={"report_date":report_date,"semantic":"rendered_operator_declaration_not_live",
        "pistes_open_declared":int(pairs["pistes"][0]),"pistes_total_declared":int(pairs["pistes"][1]),
        "km_open_declared":pairs["km"][0],"km_total_declared":pairs["km"][1],
        "lifts_running_declared":int(pairs["lifts"][0]),"lifts_total_declared":int(pairs["lifts"][1]),
        "depth_min_cm":depth[0] if depth else None,"depth_max_cm":depth[1] if depth else None,
        "quality":quality,"lift_declarations":[],"link_state":None}
    return record


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=parse_probe(a.input.read_bytes())
    a.out.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))


if __name__=="__main__":
    main()
