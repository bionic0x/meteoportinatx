#!/usr/bin/env python3
"""Observation-conditioned point column initialization, never spatial imputation."""
import argparse
import csv
import gzip
import io
import json
import math
from datetime import datetime,timedelta
from pathlib import Path
import subprocess
import zipfile
from alp_surface_energy import CI,LF,MAX_BULK_COLD_K
from alp_h11_layer_enthalpy import diagnose,geometry
from geo_obs_spatial_operator import canonical,sha,is_sha,utc

ARTIFACT=17312218350
ZIP_SHA="63fafb852776e806a07833648b89d890cc5138cf2156704649419c98d77c6815"
RAW_SHA="a4efe4fa98705abe0b8598a35b5bcf029dd100e2ea413e9887edc3b791931213"
CUTOFF="2026-12-18T09:00:00Z"


def measured(row,key,lo,hi):
    m=row[key];v=m["value"];u=m["uncertainty"]
    if m.get("kind")!="MEASURED" or not all(type(x) in (int,float) and math.isfinite(x) for x in (v,u)) or not lo<=v<=hi or u<0 or v-u<lo or v+u>hi:
        raise ValueError("missing measured value or uncertainty: "+key)
    return v,u


def initialize(raw,expected_sha,*,sample_id,as_of):
    if sha(raw)!=expected_sha:raise ValueError("external observation byte pin mismatch")
    d=json.loads(raw)
    if d["schema"]!="geo-obs-measured-snow-profile/0.1" or not is_sha(d.get("original_instrument_sha256")) or d.get("qc")!="PASS" or d.get("sample_id")!=sample_id:
        raise ValueError("unverified profile identity/QC")
    if d.get("support")!="DIRECT_POINT_PROFILE" or d.get("area_basis")!="HORIZONTAL" or d.get("depth_basis")!="VERTICAL" or not isinstance(d.get("is_synthetic"),bool):
        raise ValueError("explicit point and area basis required")
    observed,available,cutoff=(utc(x) for x in (d["observed_utc"],d["available_utc"],as_of))
    if observed!=cutoff or not observed<=available<=cutoff:
        raise ValueError("no lookahead, no spin-up of an old profile")
    lat,lon=d["lat"],d["lon"]
    if not all(type(v) in (int,float) and math.isfinite(v) for v in (lat,lon)) or not -90<=lat<=90 or not -180<=lon<=180:
        raise ValueError("invalid point location")
    layers=[];ice=[];liquid=[];cold=[];mass_lo=[];mass_hi=[];energy_lo=[];energy_hi=[]
    if not isinstance(d["layers"],list) or not 1<=len(d["layers"])<=100:
        raise ValueError("layer inventory")
    for l in d["layers"]:
        h,dh=measured(l,"depth_m",1e-6,20.)
        rho,dr=measured(l,"solid_density_kg_m3",1.,917.)
        w,dw=measured(l,"liquid_kg_m2",0.,2000.)
        t,dt=measured(l,"temperature_c",-MAX_BULK_COLD_K,0.)
        k,dk=measured(l,"conductivity_w_m_k",1e-6,10.)
        if w>0 and t!=0:raise ValueError("liquid with subfreezing layer")
        m=h*rho; e=m*CI*t+w*LF
        layer={"mass_kg_m2":m+w,"depth_m":h,"conductivity_w_m_k":k,"enthalpy_j_m2":e}
        diag=diagnose(layer)
        if abs(diag["ice_kg_m2"]-m)>1e-8 or abs(diag["liquid_kg_m2"]-w)>1e-8:
            raise ValueError("observed phase inconsistent with equilibrium")
        layers.append(layer);ice.append(m);liquid.append(w);cold.append(-m*CI*t)
        ml=(h-dh)*(rho-dr);mh=(h+dh)*(rho+dr)
        mass_lo.append(ml+w-dw);mass_hi.append(mh+w+dw)
        energy_lo.append(mh*CI*(t-dt)+(w-dw)*LF);energy_hi.append(ml*CI*(t+dt)+(w+dw)*LF)
    geometry(layers)
    im,lm,ce=map(math.fsum,(ice,liquid,cold))
    h10=None if lm>0 and ce>0 else {"ice":im,"liquid":lm,"cold_j_m2":ce}
    return {"schema":"geo-obs-profile-init/0.1","sample_id":sample_id,"input_bytes_sha256":expected_sha,
            "instrument_sha256_asserted":d["original_instrument_sha256"],"as_of":as_of,
            "is_synthetic":d["is_synthetic"],"support":"POINT_ONLY","whole_cell_representative":False,
            "h10":h10,"h10_status":"INCOMPATIBLE_MIXED_COLD_WET_LAYERS" if h10 is None else "CONDITIONAL_SAMPLE",
            "h11":{"layers":layers},"h11_status":"CONDITIONAL_SAMPLE",
            "swe_horizontal_kg_m2":im+lm,"swe_measurement_envelope_kg_m2":[math.fsum(mass_lo),math.fsum(mass_hi)],
            "enthalpy_measurement_envelope_j_m2":[math.fsum(energy_lo),math.fsum(energy_hi)],
            "uncertainty_scope":"Independent rectangular measurement envelopes, not confidence intervals or physically joint feasible bounds.",
            "operational":False,"physical_validation":False,"ledger_eligible":False}


def audit_mf(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ARTIFACT}/zip"],capture_output=True,check=True,timeout=60).stdout
    if len(raw)!=361290 or sha(raw)!=ZIP_SHA:raise ValueError("MF archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:raise ValueError("MF CRC")
        data=z.read("nivo_2026.csv.gz");m=json.loads(z.read("manifest.json"))
        if sha(data)!=RAW_SHA or m["source_sha256"]!=RAW_SHA or sha(z.read("dataset.json"))!=m["metadata_sha256"]:
            raise ValueError("MF source identity")
    allrows=list(csv.DictReader(io.StringIO(gzip.decompress(data).decode("utf-8-sig")),delimiter=";"))
    if len(allrows)!=m["rows"]:raise ValueError("MF inventory mismatch")
    regional=[x for x in allrows if 42<=float(x["lat"])<=43 and 1<=float(x["lon"])<=3]
    latest={}
    for x in regional:
        name=x["name"];t=x["validity_time"]
        latest[name]=max(t,latest.get(name,t))
    recent=[x for x in regional if x["validity_time"][:10]>="2026-12-01"]
    return {"schema":"geo-obs-mf-initialization-audit/0.1","original_sha256":ZIP_SHA,"csv_sha256":RAW_SHA,
            "source_records":len(allrows),"regional_bbox_lonlat":[1,42,3,43],"regional_records":len(regional),
            "regional_station_names":len(latest),"latest_by_name":latest,"december_records":len(recent),
            "nonempty_columns":{k:sum(bool(x[k]) for x in regional) for k in ("ht_neige","m_vol_neige","teneur_eau","t_neige")},
            "initialization_cutoff_utc":CUTOFF,"actual_initial_pack":None,"status":"UNKNOWN",
            "reasons":["No December regional observations in this frozen archive.",
                       "No layer-resolved, same-support, QC/uncertainty/availability-certified complete profile; density semantics not assumed.",
                       "Station or fresh-snow values cannot initialize an entire piste or 250m cell."],
            "operational":False,"physical_validation":False,"ledger_eligible":False}


def self_test():
    def v(x,u=0.):return {"value":x,"uncertainty":u,"kind":"MEASURED"}
    l={"depth_m":v(.2,.01),"solid_density_kg_m3":v(300.,10.),"liquid_kg_m2":v(0.),
       "temperature_c":v(-5.,.1),"conductivity_w_m_k":v(.2,.01)}
    d={"schema":"geo-obs-measured-snow-profile/0.1","original_instrument_sha256":"a"*64,"qc":"PASS","sample_id":"synthetic",
       "support":"DIRECT_POINT_PROFILE","area_basis":"HORIZONTAL","depth_basis":"VERTICAL","is_synthetic":True,
       "lat":42.3,"lon":1.9,"observed_utc":CUTOFF,"available_utc":CUTOFF,"layers":[l]}
    raw=canonical(d);r=initialize(raw,sha(raw),sample_id="synthetic",as_of=CUTOFF)
    assert r["h10"]["ice"]==60. and r["h11"]["layers"][0]["enthalpy_j_m2"]==-630000
    assert not r["whole_cell_representative"] and not r["ledger_eligible"]
    wet={**l,"liquid_kg_m2":v(1.),"temperature_c":v(0.)}
    d["layers"].append(wet);raw=canonical(d)
    assert initialize(raw,sha(raw),sample_id="synthetic",as_of=CUTOFF)["h10"] is None
    try:initialize(raw,sha(raw),sample_id="synthetic",as_of="2026-12-18T10:00:00Z")
    except ValueError:pass
    else:raise AssertionError("stale profile admitted")


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true")
    p.add_argument("--archive",type=Path);p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:self_test();return 0
    if not a.out:p.error("--out required")
    r=audit_mf(a.archive);r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,allow_nan=False);f.write("\n")
    print("MF",r["regional_records"],r["december_records"],r["nonempty_columns"],r["status"])
    return 0


if __name__=="__main__":
    raise SystemExit(main())
