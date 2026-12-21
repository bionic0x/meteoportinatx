"""Opt-in mountain build timing; no URLs, credentials, response bodies or publish."""
import argparse
from functools import wraps
import json
import os
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit
from unittest.mock import patch
import urllib.request

PROVIDERS={
"api.open-meteo.com":"open-meteo","api.met.no":"met-no","s3.amazonaws.com":"dem-aws",
"aviationweather.gov":"metar","opendata.aemet.es":"aemet","analisi.transparenciacatalunya.cat":"xema",
"public-api.meteofrance.fr":"meteo-france","www.data.gouv.fr":"data-gouv","static.data.gouv.fr":"data-gouv",
"feeds.meteoalarm.org":"meteoalarm","www.meteoclimatic.net":"meteoclimatic",
"www.climaynievepirineos.com":"cnp","www.meteociel.fr":"meteociel"
}
def provider(value):
    try:
        url=value.full_url if hasattr(value,"full_url") else value
        return PROVIDERS.get(urlsplit(url).hostname,"other")
    except (ValueError,TypeError,AttributeError):return "other"

class Journal:
    def __init__(self,path):
        self.path=path;self.n=0;self.t0=time.monotonic()
    def emit(self,row):
        with self.path.open("a",encoding="utf-8") as f:
            f.write(json.dumps({**row,"elapsed_s":round(time.monotonic()-self.t0,3)},sort_keys=True)+"\n")
    def wrap(self,fn,kind,label):
        @wraps(fn)
        def run(*a,**kw):
            self.n+=1;ident=self.n;t=time.monotonic();name=label(*a,**kw)
            self.emit({"id":ident,"kind":kind,"name":name,"event":"start"})
            state="returned"
            try:return fn(*a,**kw)
            except BaseException as e:
                state=type(e).__name__
                raise
            finally:self.emit({"id":ident,"kind":kind,"name":name,"event":"end","duration_s":round(time.monotonic()-t,3),"state":state})
        return run

def summarize(path):
    starts={};ends={};totals={}
    for line in path.read_text().splitlines():
        try:r=json.loads(line)
        except ValueError:continue # interrupted write is not complete evidence
        if r["event"]=="start":starts[r["id"]]=r
        elif r["event"]=="end":ends[r["id"]]=r
    for r in ends.values():
        k=r["kind"]+"/"+r["name"];x=totals.setdefault(k,{"calls":0,"elapsed_s":0.,"max_s":0.,"errors":0})
        x["calls"]+=1;x["elapsed_s"]+=r["duration_s"];x["max_s"]=max(x["max_s"],r["duration_s"]);x["errors"]+=r["state"]!="returned"
    return {"schema":"mountain-provider-timing/1","completed":totals,"unfinished":[r for k,r in starts.items() if k not in ends],"note":"Nested spans overlap; elapsed sums are not additive. HTTP span measures urlopen through response headers; source spans include body reads, parsing and retries. No provider skill or publication claim."}

def main():
    p=argparse.ArgumentParser();p.add_argument("--journal",type=Path,required=True);p.add_argument("--summary",type=Path);p.add_argument("--run",action="store_true");a=p.parse_args()
    if not a.run:
        print(json.dumps(summarize(a.journal),indent=2,sort_keys=True));return
    if not os.environ.get("PIRINEO_HOME") or os.environ.get("METEO_LEDGER"):raise ValueError("isolated home required; ledger forbidden")
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
    import pirineo as m
    from contextlib import ExitStack
    j=Journal(a.journal)
    def fixed(n):return lambda *args,**kw:n
    with ExitStack() as stack:
        stack.enter_context(patch.object(urllib.request,"urlopen",j.wrap(urllib.request.urlopen,"http_headers",lambda url,*args,**kw:provider(url))))
        stack.enter_context(patch.object(m.pd,"http_get",j.wrap(m.pd.http_get,"http_total",lambda url,*args,**kw:provider(url))))
        stack.enter_context(patch.object(m,"_cached",j.wrap(m._cached,"cache_source",lambda name,*args,**kw:name)))
        for n in ("src_dem","src_points_om","src_points_metno","src_grid_om","src_profile_om","src_meteoclimatic","src_metar","src_warnings","src_aemet_obs","src_xema","src_cnp","src_meteociel"):
            stack.enter_context(patch.object(m,n,j.wrap(getattr(m,n),"source",fixed(n))))
        stack.enter_context(patch.object(m,"build",j.wrap(m.build,"build",fixed("pirineo"))))
        m.build()
    if a.summary:a.summary.write_text(json.dumps(summarize(a.journal),indent=2,sort_keys=True)+"\n")

if __name__=="__main__":main()
