"""Bounded public observation witness for the frozen 19 Dec RC4 pilot.
No forecast acquisition, no private ledger or scoring; preserve raw response.
"""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from alp_xema import fetch
from alp_xema_station_profile import observed_hourly_temperature

UTC=timezone.utc
START=datetime(2026,12,19,17,tzinfo=UTC)
END=datetime(2026,12,21,15,tzinfo=UTC)
STATIONS=("DP","Z3")


def capture(out):
    start=START.strftime("%Y-%m-%dT%H:%M:%S")
    end=END.strftime("%Y-%m-%dT%H:%M:%S")
    before=datetime.now(UTC)
    if before<START+timedelta(hours=52):
        raise ValueError("second witness requires at least four mature windows per station")
    raw,url=fetch("nzvn-apee",{"$where":
        "codi_estacio in ('DP','Z3') AND codi_variable = '32' AND codi_base = 'SH' "
        "AND data_lectura >= '"+start+"' AND data_lectura < '"+end+"'",
        "$order":"data_lectura,codi_estacio","$limit":"500"})
    meta,murl=fetch("4fb2-n3yi",{"$limit":"1000"})
    after=datetime.now(UTC)
    rows=json.loads(raw)
    metadata=json.loads(meta)
    if not isinstance(rows,list) or len(rows)>=500 or len(metadata)>=1000:
        raise ValueError("truncation")
    if any(r.get("codi_estacio") not in STATIONS or str(r.get("codi_variable"))!="32" or r.get("codi_base")!="SH" for r in rows):
        raise ValueError("unexpected source rows")
    hourly={s:observed_hourly_temperature(rows,metadata,s,START,END,before) for s in STATIONS}
    out.mkdir(parents=True,exist_ok=False)
    (out/"measurements.json").write_bytes(raw)
    (out/"variables.json").write_bytes(meta)
    d={"schema":"rc4-mature-xema-witness/1","retrieved_start_utc":before.isoformat(),
       "retrieved_end_utc":after.isoformat(),"interval_start_utc":START.isoformat(),
       "interval_end_utc":END.isoformat(),"source":url,"metadata_source":murl,
       "measurements_sha256":sha256(raw).hexdigest(),"variables_sha256":sha256(meta).hexdigest(),
       "rows":len(rows),"hourly":hourly,
       "counts":{s:{k:sum(r["state"]==k for r in a) for k in ("VALID","UNKNOWN","NOT_MATURE")} for s,a in hourly.items()},
       "station_history_independently_verified":False,"forecast_pairing":False,
       "ledger_eligible":False,"skill_verified":False,"operational":False}
    (out/"receipt.json").write_text(json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in d.items() if k not in ("hourly","source","metadata_source")},sort_keys=True))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    capture(p.parse_args().out)
