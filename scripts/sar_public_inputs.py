"""Public acquisition, independent receipts; no credentials or operational claims."""
import argparse
import hashlib
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests

DATES=("2026-10-06","2026-10-18","2026-10-30","2026-11-11","2026-11-23","2026-12-05","2026-12-17")
BATHY="https://erddap.emodnet.eu/erddap/griddap/bathymetry_dtm_2024"
SOIL="https://archive-api.open-meteo.com/v1/archive"
XEMA="https://analisi.transparenciacatalunya.cat/resource/nzvn-apee.json"
LAYERS=["soil_moisture_"+x+"cm" for x in ("0_to_7","7_to_28","28_to_100","100_to_255")]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def get(session,out,name,url,params=None,limit=40000000):
    dest=out/name
    with session.get(url,params=params,timeout=(20,180),stream=True) as r:
        r.raise_for_status()
        count=0
        with dest.open("xb") as f:
            for chunk in r.iter_content(65536):
                count+=len(chunk)
                if count>limit:
                    raise ValueError("response exceeds acquisition budget")
                f.write(chunk)
        return {"file":name,"url":r.url,"bytes":count,"sha256":sha(dest),"http_status":r.status_code}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    rows=[]
    def attempt(name,fn):
        try:
            r=fn()
            rows.append(dict(name=name,status="ACQUIRED",**r))
        except Exception as exc:
            rows.append(dict(name=name,status="UNKNOWN",error=type(exc).__name__,detail=str(exc)[:240]))
        print(name,rows[-1]["status"],flush=True)
    with requests.Session() as s:
        for ext in ("das","dds"):
            attempt("emodnet_"+ext,lambda ext=ext:get(s,a.out,"emodnet."+ext,BATHY+"."+ext))
        # Fixed native coordinates; no interpolation and no LAT-to-MSL conversion.
        bounds="[(38.8):1:(39.5)][(1.0):1:(2.0)]"
        query=",".join(v+bounds for v in ("elevation","value_count","interpolation_flag","cdi_index","stdev"))
        attempt("emodnet_native",lambda:get(s,a.out,"emodnet_portinatx.nc",BATHY+".nc?"+query))
        # Intermediated ERA5-Land only; not native CDS or independent observed moisture.
        for lat,lon in ((39.1,1.5),(39.2,1.5),(39.1,1.4)):
            name=f"soil_{lat}_{lon}.json"
            attempt(name,lambda name=name,lat=lat,lon=lon:get(s,a.out,name,SOIL,dict(latitude=lat,longitude=lon,
                start_date="2026-10-10",end_date="2026-10-18",hourly=",".join(LAYERS),
                models="era5_land",timezone="UTC",cell_selection="land",elevation="nan")))
        # Original XEMA rows, no assumption about timestamp interval semantics or QC.
        for day in DATES:
            nextday=(datetime.fromisoformat(day)+timedelta(days=1)).date().isoformat()
            where=("codi_estacio in ('DP','Z3','Z9') AND codi_variable in ('32','33','35','36','38','42','40') "
                   f"AND data_lectura >= '{day}T00:00:00' AND data_lectura < '{nextday}T00:00:00'")
            name=f"xema_{day}.json"
            attempt(name,lambda name=name,where=where:get(s,a.out,name,XEMA,{"$where":where,"$order":"data_lectura,codi_estacio,codi_variable","$limit":5000}))
    receipt=dict(schema="sar-public-inputs-v1",created_utc=datetime.now(timezone.utc).isoformat(),
        results=rows,decoded=False,provider_quality_verified=False,operational=False,ledger_eligible=False)
    (a.out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False))
    files=sorted(p for p in a.out.iterdir() if p.is_file())
    (a.out/"SHA256SUMS").write_text("".join(f"{sha(p)}  {p.name}\n" for p in files))
    if not any(r["status"]=="ACQUIRED" for r in rows):
        raise SystemExit("No public input acquired")
if __name__=="__main__":
    main()
