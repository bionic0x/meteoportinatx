#!/usr/bin/env python3
"""Acquire XEMA context for four frozen spring/melt scenes."""
import argparse, io, json, subprocess, zipfile
from pathlib import Path
import geo_obs_20_xema_history as xema

ART=17359342929
ZIP_SHA="3b29beef6f9402e434696b0cb48acbab377ad109ba479c53396f51c9c949ac4f"
RECEIPT_SHA="b397d65c951c03ab9a54be59a989bb204f1f6403b75da933aae7270c714fb0a8"
CASES={
 "T31TDG_03":("2025-03-15T10:59:45.94998Z",42.34803456,1.90487838,1700),
 "T31TCH_03":("2025-03-15T10:59:36.321167Z",42.54873924,1.67166740,2300),
 "T31TDG_05":("2025-05-16T10:49:27.298612Z",42.34803456,1.90487838,1700),
 "T31TCH_05":("2025-05-16T10:49:16.022358Z",42.54873924,1.67166740,2300),
}
assert not set(CASES)&set(xema.CASES)

def source():
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    if len(raw)!=4241 or xema.sha(raw)!=ZIP_SHA:raise ValueError("native source identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.namelist()!=["seasonal-native.json"] or z.testzip() is not None:raise ValueError("source CRC")
        d=json.loads(z.read("seasonal-native.json"))
    h=d.pop("sha256_receipt")
    if h!=RECEIPT_SHA or h!=xema.sha(xema.canon(d)) or d["status"]!="REAL_NATIVE_SEASONAL":raise ValueError("native receipt")
    if {r["case"]:r["sensing_time"] for r in d["cases"]}!={k:v[0] for k,v in CASES.items()}:raise ValueError("scene timing mismatch")
    return h

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--private-archive",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:
        # Keep the original module's frozen self-test and verify complementary roster.
        xema.selftest()
        assert len(CASES)==4 and len(set(CASES)|set(xema.CASES))==8
        print("Spring roster PASS")
        return 0
    if not a.out or a.out.exists():p.error("new output required")
    xema.CASES=CASES;xema.source=source
    d=xema.run(a.private_archive);a.out.write_bytes(xema.canon(d));print(d["status"],d["requests"],d["bytes_received"])
    return 0 if d["status"]=="REAL_STATION_CONTEXT" else 2
if __name__=="__main__":
    raise SystemExit(main())
