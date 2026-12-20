#!/usr/bin/env python3
"""Replay frozen SMA tables and bulletin. Keep ambiguous snow units and intervals blocked."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import math
import re
from html.parser import HTMLParser
import regional_grid_sma as sma

def sha(raw):return hashlib.sha256(raw).hexdigest()

def verified(src,rec):
    name=rec["file"]
    if Path(name).name!=name:raise ValueError("invalid source path")
    raw=(src/name).read_bytes()
    if sha(raw)!=rec["sha256"]:raise ValueError("source digest mismatch")
    return raw

def numeric(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except (TypeError,ValueError):return None

def column_audit(table):
    rows=table["rows"]
    widths=Counter(len(r["cells"]) for r in rows)
    columns=[]
    for i in range(max(widths,default=0)):
        values=[r["cells"][i] for r in rows if i<len(r["cells"])]
        numbers=[numeric(v) for v in values]
        valid=[v for v in numbers if v is not None]
        columns.append({"index":i,"rows_with_cell":len(values),"blank":sum(not v for v in values),
                        "numeric":len(valid),"explicit_zero":sum(v==0 for v in valid),
                        "nonzero_numeric":sum(v!=0 for v in valid),
                        "raw_distinct_values":sorted(set(values))[:20]})
    return {"headers":table["headers"],"row_widths":dict(widths),"columns":columns,
            "semantic_state":"UNRESOLVED","snow_depth_cm":None}

class Bulletin(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.suppressed=0;self.text=[];self.links=[];self.scripts=[];self.embeds=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ("script","style"):self.suppressed+=1
        if tag=="script" and a.get("src"):self.scripts.append(a["src"])
        if tag=="a" and a.get("href"):self.links.append(a["href"])
        if tag in ("iframe","embed","object","img"):
            self.embeds.append({"tag":tag,**{k:a[k] for k in ("src","data","alt","title") if k in a}})
    def handle_endtag(self,tag):
        if tag in ("script","style"):self.suppressed=max(0,self.suppressed-1)
    def handle_data(self,data):
        t=" ".join(data.split())
        if not self.suppressed and t:self.text.append(t)

def bulletin(raw):
    parser=Bulletin()
    parser.feed(raw.decode("utf-8","replace"))
    tables=sma.tables(raw)
    hints=[t for t in parser.text if re.search(r"neu|neige|snow|gruix|espessor|cm|2026|desembre",t,re.I)]
    return {"tables":tables,"relevant_visible_text":hints[:100],
            "links":sorted(set(parser.links))[:100],"scripts":sorted(set(parser.scripts))[:80],
            "embeds":parser.embeds[:80],"verified_numeric_observations":0,
            "state":"RAW_BULLETIN_REVIEW_REQUIRED",
            "note":"No automatic numeric extraction without station, units, observed time and accumulation-window semantics."}

def replay(src,out):
    mr=(src/"manifest.json").read_bytes();m=json.loads(mr)
    if m["schema"]!="regional-sma-capture/1":raise ValueError("wrong source schema")
    start,end=map(dt.date.fromisoformat,m["requested_dates"])
    report={"schema":"regional-sma-replay/1","source_manifest_sha256":sha(mr),
            "source_retrieved_at":m["bulletin"]["retrieved_utc"],"stations":{},
            "actual_initial_pack":None,"calibrated":False,"verified_observation_pairs":0}
    for sid,r in m["stations"].items():
        if "file" not in r:continue
        parsed=sma.inspect(verified(src,r),start,end)
        if parsed["state"]!=r["state"]:raise ValueError("capture replay mismatch")
        if parsed["state"]=="RAW_DAILY_ROWS":
            if parsed["table"]!=r["table"]:raise ValueError("table replay mismatch")
            report["stations"][sid]={"name":r["name"],"state":parsed["state"],
                "count":parsed["count"],**column_audit(parsed["table"])}
        else:report["stations"][sid]={"name":r["name"],"state":parsed["state"]}
    if m["bulletin"].get("state")=="RAW_HTML":
        report["bulletin"]=bulletin(verified(src,m["bulletin"]))
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    compact={**report}
    if "bulletin" in compact:
        b=compact["bulletin"];compact["bulletin"]={**b,"tables":b["tables"][:4],"links":b["links"][:30],"scripts":b["scripts"][:20],"embeds":b["embeds"][:30]}
    print(json.dumps(compact,ensure_ascii=False,allow_nan=False))
def selftest():
    t={"headers":[["Date","Snow"]],"rows":[{"date":"2026-12-18","cells":["12/18/2026",""]},{"date":"2026-12-19","cells":["12/19/2026","0"]}]}
    r=column_audit(t)
    assert r["columns"][1]["blank"]==1 and r["columns"][1]["explicit_zero"]==1
    assert r["snow_depth_cm"] is None
    b=bulletin(b"<p>Neu 12 cm</p><script>hidden</script><iframe src='source'></iframe>")
    assert b["relevant_visible_text"]==["Neu 12 cm"] and b["verified_numeric_observations"]==0
    print("SMA evidence replay selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("sma"))
    p.add_argument("--out",type=Path,default=Path("regional-sma-replay"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:replay(a.source,a.out)
