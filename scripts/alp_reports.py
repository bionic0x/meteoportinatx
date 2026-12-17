#!/usr/bin/env python3
"""ALP-03: archive operator HTML; parse dated Masella declarations conservatively."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

URLS = {"masella": "https://www.masella.com/es/infoneu",
        "la-molina": "https://pirineu365.cat/es/lamolina/en-directo/infonieve/"}
HOSTS = {"masella": {"www.masella.com", "masella.com"},
         "la-molina": {"pirineu365.cat", "www.pirineu365.cat"}}
MONTHS = dict(zip(("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre").split(),
                  range(1,13)))
LIMIT = 4*1024*1024


class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def text_of(html):
    parser = Text()
    parser.feed(html)
    return " ".join(" ".join(parser.parts).split())


def unique(pattern, text, convert):
    values = {convert(m) for m in re.findall(pattern,text,re.I)}
    return next(iter(values)) if len(values)==1 else None


def masella(text):
    """A dated daily forecast is a declaration, not proof lifts are running now."""
    start = re.search(r"(?:Previsi[oó]n para el|INFO NEU MASELLA)\s+\w+,?\s+(\d{1,2})\s+de\s+(\w+)\s+de\s+(\d{4})",text,re.I)
    if not start:
        return None
    d,m,y = start.groups()
    try:
        day = datetime(int(y),MONTHS[m.lower()],int(d)).date().isoformat()
    except (ValueError,KeyError):
        return None
    body = text[start.end():]
    body = re.split(r"Masella informa\s*:",body,maxsplit=1,flags=re.I)
    summary = body[0]
    note = body[1] if len(body)>1 else ""
    pistes = unique(r"(\d+)\s*pistas abiertas",summary,int)
    km = unique(r"(\d+(?:[,.]\d+)?)\s*km esquiables",summary,lambda n:float(n.replace(",",".")))
    lifts = unique(r"(\d+)\s*remontes en funcionamiento",summary,int)
    depths = unique(r"(\d+)\s*[-–]\s*(\d+)\s*cm",summary,lambda t:tuple(map(int,t)))
    if depths and depths[0]>depths[1]:
        depths = None
    if all(v is None for v in (pistes, km, lifts)):
        return None
    if (pistes is not None and pistes > 65 or km is not None and km > 74
            or lifts is not None and lifts > 17):
        return None
    names = []
    # Only use a name if explicitly listed in the running-lifts section.
    listed = re.search(r"remontes en funcionamiento\s*(.*?)\s*Meteo Hoy",summary,re.I)
    if listed:
        for lift_id,name in (("masella:coma-oriola","Coma Oriola"),
                             ("masella:jet","Masella Jet"),("masella:jumbo","Jumbo Tosa")):
            if re.search(r"\b"+re.escape(name)+r"\b",listed.group(1),re.I):
                transport = bool(re.search(re.escape(name)+r"\s+abierto\s+s[oó]lo\s+de\s+transporte",note,re.I))
                names.append({"lift_id":lift_id,"declared_state":"open",
                              "mode":"transport_only" if transport else None})
    return {"report_date":day,"semantic":"daily_operator_declaration_not_live",
            "km_open_declared":km,"pistes_open_declared":pistes,"lifts_running_declared":lifts,
            "depth_min_cm":depths[0] if depths else None,"depth_max_cm":depths[1] if depths else None,
            "lift_declarations":names,"link_state":None}


def parse(domain, html):
    if domain not in URLS:
        raise ValueError("unknown domain")
    if domain=="masella":
        return masella(text_of(html))
    # FGC HTML shell is not evidence for the values populated dynamically.
    return None


def capture(domain, folder, opener=urllib.request.urlopen):
    now = datetime.now(timezone.utc)
    url = URLS[domain]
    result = {"domain":domain,"source_url":url,"retrieved_at":now.isoformat(),
              "operator_observed_at":None,"state":"error","report":None}
    try:
        req=urllib.request.Request(url,headers={"User-Agent":"MeteoPortinatx-ALP/0.1 (research)"})
        with opener(req,timeout=30) as resp:
            final = urlsplit(resp.geturl())
            if final.scheme!="https" or final.hostname not in HOSTS[domain]:
                raise ValueError("unexpected redirect")
            raw=resp.read(LIMIT+1)
            if len(raw)>LIMIT:
                raise ValueError("response too large")
            charset=resp.headers.get_content_charset() or "utf-8"
        digest=hashlib.sha256(raw).hexdigest()
        path=folder/(domain+".html")
        with path.open("xb") as f:
            f.write(raw)
        result["raw_sha256"]=digest
        result["raw_file"]=path.name
        result["report"]=parse(domain,raw.decode(charset,errors="replace"))
        result["state"]="parsed" if result["report"] else "not_parsed"
        if result["report"]:
            from zoneinfo import ZoneInfo
            local_day = now.astimezone(ZoneInfo("Europe/Madrid")).date().isoformat()
            result["report_date_matches_local_day"] = result["report"]["report_date"] == local_day
            if not result["report_date_matches_local_day"]:
                result["state"] = "dated_other_day"
    except (OSError,ValueError,LookupError) as exc:
        result["error_type"]=type(exc).__name__
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args(argv)
    args.out.mkdir(parents=True,exist_ok=False)
    results=[capture(domain,args.out) for domain in URLS]
    payload={"schema":"alp-operator-capture/1","records":results,
             "warning":"Operator daily declaration is not verified live operation."}
    (args.out/"manifest.json").write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",
                                           encoding="utf-8")
    print(json.dumps([{"domain":r["domain"],"state":r["state"],
                      "report_date":(r["report"] or {}).get("report_date"),
                      "km_open_declared":(r["report"] or {}).get("km_open_declared"),
                      "lift_declarations":(r["report"] or {}).get("lift_declarations")} for r in results]))
    return 0 if all(r["state"]!="error" for r in results) else 1


if __name__=="__main__":
    raise SystemExit(main())
