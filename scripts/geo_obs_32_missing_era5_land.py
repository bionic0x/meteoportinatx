#!/usr/bin/env python3
"""Recover only the missing ERA5-Land response. Preserve the earlier protected partial receipt."""
import argparse, io, json, subprocess, zipfile
from pathlib import Path
from geo_obs_30_spring_meteo import CASES, Reader, reanalysis, sha, canon
ART=17361720190
ZIP_SHA="a9b8b7df51b3313e6bf4650f95e0da606c4e861f151eef653f6e3ff18a22ffab"
RECEIPT_SHA="24ca9be9d88e624b0c2e2b1066987562eddaa17f1ebb9dc700ab8fd4e883cb82"
CASE="T31TCH_03"
ROLE=CASE+"-era5_land"
VARIABLES=("temperature_2m","relative_humidity_2m","snow_depth")
def validate(raw):
    assert len(raw)==3426 and sha(raw)==ZIP_SHA
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist()==["spring-meteo.json"] and z.testzip() is None
        d=json.loads(z.read("spring-meteo.json"))
    h=d.pop("sha256_receipt")
    assert h==RECEIPT_SHA==sha(canon(d))
    assert d["errors"]=={ROLE:"URLError"} and d["status"]=="PARTIAL_OR_BLOCKED"
    assert d["private_archive"] and len(d["sources"])==10 and ROLE not in d["sources"]
    assert all(v["private_readback"] for v in d["sources"].values())
    assert set(d["france"])=={"09","66"} and sum(len(v) for v in d["reanalysis"].values())==7
    return d
def run(private):
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],check=True,stdout=subprocess.PIPE,timeout=30).stdout
    validate(raw)
    store=None
    if private:
        from archive_store import GDriveStore
        store=GDriveStore()
    rd=Reader(store)
    out={"schema":"geo-obs32-missing-era5-land/1","source_receipt_sha256":RECEIPT_SHA,"case":CASE,"role":ROLE,"physical_validation":False,"ledger_eligible":False,"pixel_regime":"UNKNOWN","native_cds":False,"private_archive":private}
    try:
        out["reanalysis"]=reanalysis(rd,CASE,CASES[CASE],"era5_land",VARIABLES)
        assert all(v["valid_24h"]==24 and v["floor_valid"] for v in out["reanalysis"]["variables"].values())
        assert len(rd.refs)==1 and ROLE in rd.refs and (not private or rd.refs[ROLE]["private_readback"])
        out["status"]="REAL_DERIVED_RESPONSE_READBACK" if private else "PUBLIC_DERIVED_RESPONSE"
    except Exception as e:
        out.update(status="PARTIAL_OR_BLOCKED",error=type(e).__name__)
    out.update(sources=rd.refs,requests=rd.requests,bytes_received=rd.bytes)
    out["sha256_receipt"]=sha(canon(out))
    return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--private-archive",action="store_true");p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    d=run(a.private_archive)
    with a.out.open("xb") as f:f.write(canon(d))
    print(d["status"],d["requests"],d["bytes_received"])
    raise SystemExit(0 if d["status"] in ("PUBLIC_DERIVED_RESPONSE","REAL_DERIVED_RESPONSE_READBACK") else 2)
