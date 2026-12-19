#!/usr/bin/env python3
"""One-shot archived Grandvalira joint thermal/forcing pilot; no operational use."""
import argparse
import hashlib
import json
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import alp_single_run_probe as probe
from alp_microclimate import field, finite, interpolate, utc
from geo05_grandvalira_native_coverage import sample_column
from geo05_grandvalira_native_probe import BANDS, CELLS, PLAN_SHA256

# Explicit historical requests from the archived receipt, not today's latest cycle.
# GFS025 is a new candidate at the IFS reference initialization, not an old capture.
RUNS = {"ecmwf_ifs025": "2026-12-18T06:00", "icon_eu": "2026-12-18T09:00",
        "meteofrance_arome_france": "2026-12-18T09:00",
        "meteofrance_arome_france_hd": "2026-12-18T09:00",
        "ncep_gfs025": "2026-12-18T06:00"}
START = datetime(2026, 12, 18, 16, tzinfo=timezone.utc)
TIMES = tuple(START+timedelta(hours=i) for i in range(72))
FORCING = {
    "wind_speed_10m": (("m/s",), 0, 150),
    "wind_direction_10m": (("°",), 0, 360),
    "wind_gusts_10m": (("m/s",), 0, 200),
    "shortwave_radiation": (("W/m²","W/m2"), 0, 1500),
    "cloud_cover": (("%",), 0, 100),
    "precipitation": (("mm",), 0, 500),
    "rain": (("mm",), 0, 500),
    "snowfall": (("cm",), 0, 500),
}


def forcing(row, model, key, i):
    units, low, high = FORCING[key]
    v = field(row, model, key, i, len(row["hourly"]["time"]), units)
    return v if finite(v) and low <= v <= high else None


def summarize(row, model, lat, lon):
    if not isinstance(row, dict) or row.get("error") or row.get("utc_offset_seconds") != 0:
        raise ValueError("Invalid response or timezone")
    a,b = row.get("latitude"),row.get("longitude")
    if not finite(a) or not finite(b) or abs(a-lat)>0.3 or abs(b-lon)>0.4:
        raise ValueError("Unexpected returned coordinates")
    labels = row["hourly"]["time"]
    for label in labels:
        d=datetime.fromisoformat(label.replace("Z","+00:00"))
        if d.tzinfo is not None and d.utcoffset()!=timedelta(0):
            raise ValueError("Non UTC label")
    axis=[utc(t) for t in labels]
    if not axis or axis!=sorted(set(axis)):
        raise ValueError("Invalid source axis")
    idx={t:i for i,t in enumerate(axis)}
    counts={k:0 for k in FORCING}
    known=wind=solar=joint=0
    returned=0
    for t in TIMES:
        if t not in idx:
            continue
        i=idx[t]
        returned+=1
        values={k:forcing(row,model,k,i) for k in FORCING}
        for k,v in values.items():
            counts[k]+=v is not None
        w=all(values[k] is not None for k in ("wind_speed_10m","wind_direction_10m"))
        s=values["shortwave_radiation"] is not None
        pts=sample_column(row,model,i)
        n=sum(finite((interpolate(pts,z+2) or {}).get("tw_c")) for z in BANDS)
        known+=n
        wind+=n if w else 0
        solar+=n if s else 0
        joint+=n if w and s else 0
    return {"returned_lat":a,"returned_lon":b,"model_surface_m":row.get("elevation"),
            "returned_hours":returned,"expected_hours":len(TIMES),"field_known_hours":counts,
            "known_tw_band_hours":known,"known_tw_wind_band_hours":wind,
            "known_tw_shortwave_band_hours":solar,"known_tw_wind_shortwave_band_hours":joint,
            "expected_band_hours":len(TIMES)*len(BANDS)}


def run(out, get=probe.get, now=probe.now):
    out.mkdir(parents=True,exist_ok=True)
    receipt={"kind":"ARCHIVED_EXPLICIT_RUN_PILOT","operational":False,
             "start_utc":START.isoformat(),"hours":72,"cells":CELLS,"bands_m":BANDS,
             "plan_sha256":PLAN_SHA256,"models":{},"longwave_down_w_m2":None,
             "cycle_attestation":"requested archived cycle, not independently provider-attested",
             "radiation_semantics":"shortwave_radiation is preceding-hour mean horizontal solar flux; not longwave",
             "source_docs":"https://open-meteo.com/en/docs/single-runs-api"}
    stop=False
    for model,cycle in RUNS.items():
        result={"requested_cycle":cycle+"Z","cells":{},"status":"UNKNOWN"}
        receipt["models"][model]=result
        if stop:
            result["status"]="NOT_REQUESTED_AFTER_429"
            continue
        for cell,(lat,lon,_) in CELLS.items():
            q=urllib.parse.urlencode({"latitude":lat,"longitude":lon,"elevation":"nan",
               "cell_selection":"nearest","models":model,"run":cycle,
               "hourly":",".join((*probe.FIELDS,*FORCING)),"timezone":"UTC",
               "forecast_days":3,"wind_speed_unit":"ms"})
            name=f"{model}-{cell.replace(':','-')}.json"
            try:
                raw=get(probe.ENDPOINT+"?"+q)
                (out/name).write_bytes(raw)
                result["cells"][cell]={"response_sha256":hashlib.sha256(raw).hexdigest(),
                    "acquired_utc":now().isoformat(),**summarize(json.loads(raw),model,lat,lon)}
            except (OSError,ValueError,TypeError,KeyError) as exc:
                status=getattr(exc,"code",None)
                result["cells"][cell]={"status":"UNKNOWN","error_type":type(exc).__name__,"http_status":status}
                if status==429:
                    stop=True
                    result["status"]="RATE_LIMITED"
                    break
                if status in (400,401,403,404,422):
                    result["status"]="MODEL_REQUEST_REJECTED"
                    break
        if result["status"]=="UNKNOWN":
            result["status"]="CAPTURED_UNATTESTED" if any(c.get("returned_hours",0)>0 for c in result["cells"].values()) else "NO_USABLE_RESPONSE"
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({m:{"status":v["status"],"cells_usable":sum("returned_hours" in c for c in v["cells"].values()),
          "tw":sum(c.get("known_tw_band_hours",0) for c in v["cells"].values()),
          "tw_wind":sum(c.get("known_tw_wind_band_hours",0) for c in v["cells"].values()),
          "tw_solar":sum(c.get("known_tw_shortwave_band_hours",0) for c in v["cells"].values()),
          "tw_wind_solar":sum(c.get("known_tw_wind_shortwave_band_hours",0) for c in v["cells"].values()),
          "expected":len(CELLS)*len(BANDS)*len(TIMES),
          "errors":{k:c for k,c in v["cells"].items() if "error_type" in c}}
          for m,v in receipt["models"].items()}))
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir",type=Path,required=True)
    run(p.parse_args().out_dir)


if __name__=="__main__":
    main()
