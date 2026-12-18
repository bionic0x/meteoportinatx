#!/usr/bin/env python3
"""One-shot Grandvalira regional vertical availability pilot; no operational use."""
import argparse
import hashlib
import json
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import alp_single_run_probe as probe
from alp_microclimate import column, interpolate, vertical_evidence, finite

# From verified thermal-plan.json, run 50322625501, artifact 17238009090.
PLAN_SHA256 = "5d335abab1b7924519c28562c905e08659ebb14d604ae98f6b558bc9c390ded0"
CELLS = {"1064:41": (42.56, 1.64, 775), "1063:43": (42.52, 1.72, 499),
         "1064:42": (42.56, 1.68, 496), "1063:42": (42.52, 1.68, 275),
         "1064:40": (42.56, 1.60, 58), "1064:43": (42.56, 1.72, 12)}
BANDS = tuple(range(1650, 2651, 50))
UTC = timezone.utc


def summarize(row, model, acquired, lat, lon):
    if not isinstance(row, dict) or row.get("error") or row.get("utc_offset_seconds") != 0:
        raise ValueError("Invalid response or timezone")
    a,b = row.get("latitude"),row.get("longitude")
    if not finite(a) or not finite(b) or abs(a-lat)>0.3 or abs(b-lon)>0.4:
        raise ValueError("Unexpected returned coordinates")
    times = [datetime.fromisoformat(t.replace("Z","+00:00")) for t in row["hourly"]["time"]]
    if not times or any(t.tzinfo is not None and t.utcoffset()!=timedelta(0) for t in times):
        raise ValueError("Invalid UTC axis")
    times = [t.replace(tzinfo=UTC) for t in times]
    if len(set(times))!=len(times) or times!=sorted(times):
        raise ValueError("Invalid time order")
    idx = [i for i,t in enumerate(times) if acquired<t<=acquired+timedelta(hours=72)]
    cols = [column(row,model,i) for i in idx]
    # Require explicit surface anchor; do not infer missing surface from a pressure level.
    cols = [c if c and c[0][4]=="surface" else [] for c in cols]
    counts = {}
    for z in BANDS:
        values = [(interpolate(c,z+2) or {}).get("tw_c") for c in cols]
        counts[str(z)] = sum(finite(v) for v in values)
    return {"returned_lat":a,"returned_lon":b,"model_surface_m":row.get("elevation"),
            "returned_future_hours":len(idx),"known_band_hours":counts,
            "known_band_hours_total":sum(counts.values()),"expected_band_hours":len(idx)*len(BANDS),
            "anchored_columns":sum(bool(c) for c in cols),
            "vertical_qc":vertical_evidence(row,model,idx)}


def run(out, get=probe.get, now=probe.now):
    out.mkdir(parents=True,exist_ok=True)
    receipt={"status":"EXPERIMENTAL","plan_sha256":PLAN_SHA256,"cells":CELLS,
             "bands_m":BANDS,"models":{},"scope":"band coverage only, not exact asset-hours",
             "cycle_attestation":"requested single-run, not independently provider-attested",
             "operational":False}
    rate_limited=False
    for model in probe.MODELS:
        result={"status":"UNKNOWN","cells":{}}
        receipt["models"][model]=result
        if rate_limited:
            result["status"]="NOT_REQUESTED_AFTER_429"
            continue
        try:
            component,=probe.PROBE_COMPONENTS[model]
            url=probe.META_DET_URL.format(component)
            before=get(url)
            (out/f"{model}-metadata-before.json").write_bytes(before)
            cycle=probe.cycle(before,now())
            result["requested_cycle"]=cycle.isoformat()
            for cell,(lat,lon,_) in CELLS.items():
                key=cell.replace(":","-")
                q=urllib.parse.urlencode({"latitude":lat,"longitude":lon,"elevation":"nan",
                    "cell_selection":"nearest","models":model,"run":cycle.strftime("%Y-%m-%dT%H:%M"),
                    "hourly":",".join(probe.FIELDS),"timezone":"UTC","forecast_days":3})
                try:
                    raw=get(probe.ENDPOINT+"?"+q)
                    acquired=now()
                    (out/f"{model}-{key}.json").write_bytes(raw)
                    result["cells"][cell]={**summarize(json.loads(raw),model,acquired,lat,lon),
                        "acquired_utc":acquired.isoformat(),"response_sha256":hashlib.sha256(raw).hexdigest()}
                except (OSError,ValueError,TypeError,KeyError) as exc:
                    status=getattr(exc,"code",None)
                    result["cells"][cell]={"status":"UNKNOWN","error_type":type(exc).__name__,"http_status":status}
                    if status==429:
                        rate_limited=True
                        break
            if rate_limited:
                result["status"]="RATE_LIMITED_UNVERIFIED"
                continue
            after=get(url)
            (out/f"{model}-metadata-after.json").write_bytes(after)
            result["cycle_after"]=probe.cycle(after,now()).isoformat()
            result["status"]=("CYCLE_CHANGED_UNKNOWN" if result["cycle_after"]!=cycle.isoformat()
                else "CAPTURED_UNATTESTED" if any(c.get("known_band_hours_total",0)>0 for c in result["cells"].values())
                else "UNKNOWN_NO_VERTICAL_COVERAGE")
        except (OSError,ValueError,TypeError,KeyError) as exc:
            status=getattr(exc,"code",None)
            result.update(error_type=type(exc).__name__,http_status=status)
            if status==429:
                rate_limited=True
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps({m:{"status":v["status"],"cells":{k:{"known":c.get("known_band_hours_total"),
          "expected":c.get("expected_band_hours"),"http_status":c.get("http_status")} for k,c in v["cells"].items()}}
          for m,v in receipt["models"].items()}))
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir",type=Path,required=True)
    a=p.parse_args()
    run(a.out_dir)


if __name__=="__main__":
    main()
