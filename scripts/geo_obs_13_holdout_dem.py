#!/usr/bin/env python3
"""Independent public DSM grid on the exact frozen SNW/SCL holdouts.
No private optical arrays or credentials. Same 20m centres; DSM native ~30m.
"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import numpy as np
from pyproj import Transformer
from geo_obs_terrain import Terrain, PINS, solar, normal_incidence, ray_horizons, classify
from geo_obs_alpha_gate import evaluate

CASES=(
    ("T31TCH_07","2026-12-07T10:49:18.440096+00:00",(390440,4711060,391440,4712060)),
    ("T31TDG_07","2026-12-07T10:49:29.702245+00:00",(409300,4688500,410300,4689500)),
    ("T31TDG_15","2026-12-15T10:59:22.337488+00:00",(409300,4688500,410300,4689500)),
)
STATES=("SELF_SHADOW","CAST_SHADOW","ILLUMINATED","MARGINAL","UNKNOWN","NIGHT")

def digest(doc):
    return hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def array(v):
    return [float(x) if np.isfinite(x) else None for x in v]

def calculate(terrain,case):
    key,ts,extent=case;l,b,r,t=extent
    x,y=np.meshgrid(np.arange(l+10,r,20),np.arange(t-10,b,-20))
    if x.shape!=(50,50):raise ValueError("fixed support")
    x,y=x.ravel(),y.ravel()
    lon,lat=Transformer.from_crs(32631,4326,always_xy=True).transform(x,y)
    e,n,u,az,el=solar(datetime.fromisoformat(ts),lat,lon)
    z,gx,gy=terrain.slopes(lon,lat)
    inc=normal_incidence(gx,gy,e,n,u)
    slope=np.degrees(np.arctan(np.hypot(gx,gy)))
    h5=[];h10=[]
    for i in range(0,len(z),512):
        sl=slice(i,i+512);h=ray_horizons(terrain,lon[sl],lat[sl],az[sl],z[sl])
        h5.extend(h[5000]);h10.extend(h[10000])
    h5=np.asarray(h5);h10=np.asarray(h10)
    s5=classify(inc,el,h5);s10=classify(inc,el,h10)
    counts={str(r):{s:int((v==s).sum()) for s in STATES} for r,v in [(5000,s5),(10000,s10)]}
    if any(sum(v.values())!=2500 for v in counts.values()):raise ValueError("cell closure")
    return {"case":key,"tile_sensing_time":ts,"extent_m":extent,"shape":[50,50],"row_order":"north_to_south","column_order":"west_to_east","cell_spacing_m":20,
        "fields":{"elevation_m":array(z),"slope_deg":array(slope),"cos_incidence":array(inc),"solar_azimuth_deg":array(az),"solar_elevation_deg":array(el),"horizon_5km_deg":array(h5),"horizon_10km_deg":array(h10),"state_5km":s5.tolist(),"state_10km":s10.tolist()},
        "class_counts":counts}

def gate(e):
    m=e["evidence_refs"]["morphology_residual"]
    if m["common_cells"]!=7500 or sum(m["fp_classes"].values())!=32 or sum(m["fn_snow_max_bins"].values())!=48 or m["physical_validation"] or m["independent_terrain_join"] is not True:
        raise ValueError("residual scope")
    if any(sum(m[k].values())!=7500 for k in ("square5","square7")):raise ValueError("matrix closure")
    d=evaluate(e)
    if d["status"]!="NO_GO" or d["owner_approval"] or len(d["advertised_stream_blockers"])!=9:
        raise ValueError("unexpected widening")
    return d

def self_test():
    class Flat:
        def slopes(self,lon,lat):return np.full(lon.shape,2000.),np.zeros(lon.shape),np.zeros(lon.shape)
        def sample(self,lon,lat):return np.full(lon.shape,2000.)
    r=calculate(Flat(),CASES[0]);assert r["class_counts"]["10000"]["ILLUMINATED"]==2500
    assert len(r["fields"]["cos_incidence"])==2500
    print("Fixed grid flat DEM and solar geometry PASS")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--dem",type=Path);p.add_argument("--evidence",type=Path,required=True);p.add_argument("--out",type=Path);a=p.parse_args()
    decision=gate(json.loads(a.evidence.read_bytes()))
    if a.self_test:self_test();return 0
    if not a.dem or not a.out:p.error("--dem and --out required")
    t=Terrain(a.dem);rows=[calculate(t,c) for c in CASES]
    out={"schema":"geo-obs-13-public-dem-holdout/1","source_receipt_sha256":"e7ac6265dc765d88fee9ca06057bb8ee5fadc8014a44e3dc46064a1c87da0e70","crs":"EPSG:32631","dem_sha256":PINS,"cases":rows,
        "scope":"DSM cell-centre sampling and geometric sun; 5/10 km sampled horizons, 2 degree ambiguity margin. Not measured shadow, no optical arrays or physical validation.","physical_validation":False,"ledger_eligible":False,"alpha_decision":decision}
    out["sha256_receipt"]=digest(out)
    with a.out.open("x",encoding="utf-8") as f:json.dump(out,f,separators=(",",":"),allow_nan=False);f.write("\n")
    print("Public DSM holdout grid computed",[(r["case"],r["class_counts"]["10000"]) for r in rows])
    return 0
if __name__=="__main__":raise SystemExit(main())
