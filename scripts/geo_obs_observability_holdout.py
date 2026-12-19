#!/usr/bin/env python3
"""Frozen retrospective date holdout; no gate refitting or prospective claim."""
import argparse
import hashlib
import json
from pathlib import Path
from geo_obs_e1b_raster_probe import canonical, safe_error, sha
from geo_obs_fsc_tcd_join import run as joint_run
from geo_obs_observability import diagnostic, self_test
from geo_obs_terrain import Terrain

MANIFEST_BLOB="4279913a0873bc1bf3a6df4ee46b1752b855d32a"
GATE_BLOB="ec80fcb131f242f92879eb92104fffc0a63d373c"
DATES=("2026-12-05","2026-12-10","2026-12-12")

def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()

def validate(raw):
    if blob(raw)!=MANIFEST_BLOB:
        raise ValueError("holdout manifest changed")
    source=Path(__file__).with_name("geo_obs_observability.py").read_bytes()
    if blob(source)!=GATE_BLOB:
        raise ValueError("candidate gate code changed")
    m=json.loads(raw)
    if {s["date"] for s in m["samples"]}!=set(DATES) or len(m["samples"])!=6:
        raise ValueError("invalid holdout inventory")
    if set(m["development_dates"])&set(DATES):
        raise ValueError("development overlap")
    return m

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    for name in ("fsc","tcd","dem","out"):
        p.add_argument("--"+name,type=Path)
    p.add_argument("--site");p.add_argument("--date");a=p.parse_args()
    if a.self_test:
        self_test()
        if a.fsc:
            validate(a.fsc.read_bytes())
        return 0
    if not all((a.fsc,a.tcd,a.dem,a.out,a.site,a.date)) or a.date not in DATES:
        p.error("fixed holdout manifest, site and date required")
    f=a.fsc.read_bytes();t=a.tcd.read_bytes()
    try:
        m=validate(f)
        dem=Terrain(a.dem)
        def extra(*args):
            d=diagnostic(dem,*args)
            d["validation_class"]="RETROSPECTIVE_HELD_OUT_DATES"
            d["note"]="Held-out dates, same sites and winter period; not prospective or spatial validation. No cloud predictor."
            return d
        r=joint_run(m,json.loads(t),a.site,a.date,extra_diagnostic=extra)
        r["schema"]="geo-obs-observability-holdout/0.1"
        r["scope"]="Frozen geometric candidates evaluated on unexamined historical dates; no probability calibration."
    except Exception as exc:
        r={"schema":"geo-obs-observability-holdout/0.1","site":a.site,"date":a.date,"gate":"ERROR","ledger_eligible":False,**safe_error(exc)}
    r["validation_class"]="RETROSPECTIVE_HELD_OUT_DATES"
    r["fsc_manifest_sha256"]=sha(f);r["tcd_manifest_sha256"]=sha(t)
    r["gate_source_git_blob"]=GATE_BLOB;r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as o:
        json.dump(r,o,indent=2,allow_nan=False);o.write("\n")
    print("holdout gate="+r["gate"])
    return 0 if r["gate"]=="COMPLETE_DIAGNOSTIC" else 2

if __name__=="__main__":
    raise SystemExit(main())
