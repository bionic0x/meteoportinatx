"""Bounded recovery of native-grid candidate soil moisture via Open-Meteo.
No native CDS/SMAP or physical validation claims. Preserve nulls and original bytes.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import requests

URL = "https://archive-api.open-meteo.com/v1/archive"
LAYERS = ["soil_moisture_"+v+"cm" for v in ("0_to_7","7_to_28","28_to_100","100_to_255")]
CASES = [
 ("island_land_1","era5_land",39.0,1.4,"2026-10-10","2026-10-18",1.0),
 ("island_land_2","era5_land",39.0,1.5,"2026-10-10","2026-10-18",0.9324),
 ("island_land_3","era5_land",38.9,1.3,"2026-10-10","2026-10-18",0.8004),
 ("island_land_4","era5_land",38.9,1.4,"2026-10-10","2026-10-18",0.7452),
 ("portinatx_candidate","era5_land",39.1,1.5,"2026-10-10","2026-10-18",0.5794),
 ("island_era5","era5",39.0,1.5,"2026-10-10","2026-10-18",0.5794),
 ("historical_island","era5_land",39.0,1.4,"2024-10-10","2024-10-18",1.0),
 ("mainland_control","era5_land",39.0,-0.5,"2026-10-10","2026-10-18",None),
]
COAST_SOURCE_SHA="ad4e7edd7ff820ccb5feee4ffeb66e781fbfacac002c3eafe12a605270585e45"

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def assess(payload, model, lat, lon, start, end):
    first=datetime.fromisoformat(start)
    count=(datetime.fromisoformat(end)-first).days*24+24
    expected=[(first+timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(count)]
    hour=payload["hourly"]
    units=payload["hourly_units"]
    if hour["time"] != expected or payload["utc_offset_seconds"] != 0:
        raise ValueError("Unexpected temporal support")
    if abs(float(payload["latitude"])-lat)>1e-3 or abs(float(payload["longitude"])-lon)>1e-3:
        raise ValueError("Returned center differs from requested grid candidate")
    layers={}
    for k in LAYERS:
        v=hour[k]
        if len(v)!=count or units[k]!="m³/m³":
            raise ValueError("Unexpected layer support or units")
        valid=[float(x) for x in v if x is not None]
        if any(not math.isfinite(x) or not 0<=x<=1 for x in valid):
            raise ValueError("Invalid soil water content")
        layers[k]={"valid":len(valid),"expected":count,"min":min(valid,default=None),"max":max(valid,default=None)}
    total=sum(x["valid"] for x in layers.values())
    status="CANDIDATE_COMPLETE" if total==4*count else ("NO_DATA" if total==0 else "PARTIAL")
    return dict(status=status,returned_latitude=payload["latitude"],returned_longitude=payload["longitude"],
                elevation=payload.get("elevation"),valid=total,expected=4*count,layers=layers)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    rows=[]
    with requests.Session() as session:
        for name,model,lat,lon,start,end,fraction in CASES:
            row=dict(name=name,model_requested=model,latitude=lat,longitude=lon,
                     start=start,end=end,geographic_land_fraction_candidate=fraction)
            path=a.out/(name+".json")
            try:
                with session.get(URL,params=dict(latitude=lat,longitude=lon,start_date=start,end_date=end,
                       hourly=",".join(LAYERS),models=model,timezone="UTC",cell_selection="nearest",elevation="nan"),
                       timeout=(15,60),stream=True) as response:
                    row["http_status"]=response.status_code
                    row["url"]=response.url
                    total=0
                    with path.open("xb") as f:
                        for chunk in response.iter_content(65536):
                            total+=len(chunk)
                            if total>2000000:
                                raise ValueError("Response exceeds bounded acquisition")
                            f.write(chunk)
                    row["sha256"]=sha(path)
                    response.raise_for_status()
                row.update(assess(json.loads(path.read_text()),model,lat,lon,start,end))
            except Exception as exc:
                row.update(status="UNKNOWN",error=type(exc).__name__,detail=str(exc)[:160])
            rows.append(row)
            print(name,row["status"],row.get("valid"),flush=True)
    receipt=dict(schema="sar-soil-recovery-v1",created_utc=datetime.now(timezone.utc).isoformat(),
                 coastline_sha256=COAST_SOURCE_SHA,results=rows,intermediated=True,
                 native_cds_verified=False,model_land_mask_verified=False,physical_validation=False,
                 operational=False,ledger_eligible=False)
    (a.out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False))
    files=sorted(a.out.iterdir())
    (a.out/"SHA256SUMS").write_text("".join(f"{sha(x)}  {x.name}\n" for x in files))
    if not any(r["status"]=="CANDIDATE_COMPLETE" and r["name"] not in ("historical_island","mainland_control") for r in rows):
        raise SystemExit("No complete island soil candidate")

if __name__=="__main__":
    main()
