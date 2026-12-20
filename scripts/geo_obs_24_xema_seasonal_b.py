#!/usr/bin/env python3
"""Complement the first four XEMA windows on the frozen second seasonal tranche."""
import argparse, io, json, subprocess, zipfile
from pathlib import Path
import geo_obs_20_xema_history as xema

ART=17340095282
ZIP_SHA="3f0775832606317f13d63893f0376cd80c3bc118671f3b4507d96cb919a8dab0"
RECEIPT_SHA="7957361c8eb4884a0804c6b3112db325abce1da9a816def00b95536e7a07a78a"
CASES={
 "T31TCH_01":("2025-01-01T10:49:16.00549Z",42.54873924,1.67166740,2300),
 "T31TDG_04":("2025-04-01T10:49:49.787333Z",42.34803456,1.90487838,1700),
 "T31TCH_07":("2025-07-02T10:49:33.320294Z",42.54873924,1.67166740,2300),
 "T31TDG_10":("2025-10-01T10:59:38.076938Z",42.34803456,1.90487838,1700),
}
assert not set(CASES)&set(xema.CASES)

def source():
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    if len(raw)!=4440 or xema.sha(raw)!=ZIP_SHA:raise ValueError("native source identity")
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
        print("Complementary roster PASS")
        return 0
    if not a.out or a.out.exists():p.error("new output required")
    xema.CASES=CASES;xema.source=source
    d=xema.run(a.private_archive);a.out.write_bytes(xema.canon(d));print(d["status"],d["requests"],d["bytes_received"])
    return 0 if d["status"]=="REAL_STATION_CONTEXT" else 2
if __name__=="__main__":
    raise SystemExit(main())
