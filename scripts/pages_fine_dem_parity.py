"""Public-only cold/warm terrain replay. No forecasts, secrets or deployment."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import pirineo as p


def replay(cache):
    sig=p.pages_dem_signature()
    calls=[]
    original=p.pd.http_get
    def bounded(url,*args,**kwargs):
        if not url.startswith("https://s3.amazonaws.com/elevation-tiles-prod/terrarium/"):
            raise ValueError("only public terrain requests")
        if len(calls)>=len(p.pages_tile_roster()):
            raise ValueError("request bound")
        calls.append(1)
        return original(url,*args,**kwargs)
    started=time.monotonic()
    with patch.object(p.pd,"http_get",side_effect=bounded):
        cold=p.src_dem()
        pois=p.resolve_pois(cold)
        p._write_pages_dem(cache,p.seal_pages_dem(cold,pois,sig))
    cold_s=time.monotonic()-started
    started=time.monotonic()
    with patch.object(p.pd,"http_get",side_effect=AssertionError("warm network forbidden")):
        warm,restored=p.verify_pages_dem(json.loads(cache.read_text()),sig)
        if cold!=warm or pois!=restored or p.resolve_pois(warm)!=pois:
            raise ValueError("cold/warm terrain mismatch")
        if p.pack_dem(cold)!=p.pack_dem(warm):
            raise ValueError("public DEM mismatch")
    warm_s=time.monotonic()-started
    if len(calls)!=len(p.pages_tile_roster()):raise ValueError("cold request roster")
    return {"schema":"pages-fine-terrain-parity/1","cold_requests":len(calls),"warm_requests":0,
            "tiles":len(cold["_tiles"]),"samples":sum(len(a) for _,a in cold["_tiles"].values()),
            "pois":len(pois),"exact_terrain":True,"exact_public_dem":True,"exact_pois":True,
            "cold_s":cold_s,"warm_s":warm_s,"cache_bytes":cache.stat().st_size,
            "cache_sha256":hashlib.sha256(cache.read_bytes()).hexdigest(),
            "operational":False,"note":"Terrain-only; not full production acquisition timing."}


if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("--cache",type=Path,required=True)
    a.add_argument("--out",type=Path,required=True)
    x=a.parse_args()
    d=replay(x.cache)
    x.out.write_text(json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n")
    print(json.dumps(d,sort_keys=True))
