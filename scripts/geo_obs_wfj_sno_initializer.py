#!/usr/bin/env python3
"""Frozen WFJ SNO/CAAML initialization and finite native-layer shadow replay."""
import argparse
import collections
import io
import json
import math
import subprocess
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

from alp_h11_layer_enthalpy import geometry, diagnose, WATER_DENSITY
from alp_surface_energy import CI, LF
from geo05_snow_density_volume import ICE_DENSITY
from geo_obs_h11_hydraulic_skin import step, skin
from geo_obs_h11_mass_exchange import totals
from geo_obs_wfj_positive import source, observations, forcing, utc, LOCAL, STEP, metric
from geo_obs_wfj_state_sensitivity import valid
from geo_obs_wfj_mixed_boundary_shadow import verified, ART, ZIP
from geo_obs_spatial_operator import canonical, sha

START=datetime(2017,1,3,9,30)
PREFIX="wfj-complementary-originals/ice_layers/"
INNER=PREFIX+"002-wfj_ice_layers_dataset.zip"
SNO="data/SNOWPACK_InitFiles/WFJ2_ObsProfileInit_20170103.sno"
CAAML="data/TraditionalProfiles/20170103/5wj-20170103_niViz6_82594.caaml"
INI="data/SNOWPACK_InitFiles/iowfj_IceR.ini"
PINS={SNO:"01fc3483da5afe3f1eb88075afe73d11770fc094887c51ed520b801d2ffe383d",
      CAAML:"718ea9ace264a84a5fb656de249261091d052546e681bcb2772b865e1767472e",
      INI:"5fd18aba799c5d53284d72b2acb236f435e0c7b151d8d28d3d85bf47a92f3711"}
NS={"c":"http://caaml.org/Schemas/SnowProfileIACS/v6.0.3"}

def original(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if sha(raw)!=ZIP:
        raise ValueError("archive identity")
    # Verify existing receipt, DOI metadata and all original resources without re-acquisition.
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        with zipfile.ZipFile(io.BytesIO(z.read(INNER))) as q:
            if q.testzip() is not None or len(set(q.namelist()))!=len(q.namelist()):
                raise ValueError("inner CRC or duplicates")
            files={n:q.read(n) for n in q.namelist() if not n.endswith("/")}
    for n,pin in PINS.items():
        if sha(files[n])!=pin:raise ValueError("member identity "+n)
    return raw,files

def conductivity(rho):
    # Yen (1981) density-only sensitivity, not measured conductivity.
    return 2.22362*(rho/1000.)**1.885

def parse_sno(raw):
    head,data=raw.decode("ascii").split("[DATA]",1)
    h=dict(tuple(v.strip() for v in x.split("=",1)) for x in head.splitlines() if "=" in x)
    if h["station_id"]!="WFJ2" or h["tz"]!="1" or datetime.fromisoformat(h["ProfileDate"])!=START:
        raise ValueError("profile identity/time")
    names=h["fields"].split();rows=[]
    for line in data.splitlines():
        if not line.strip():continue
        vals=line.split()
        if len(vals)!=len(names):raise ValueError("field count")
        d=dict(zip(names[1:],map(float,vals[1:])))
        if not all(math.isfinite(x) for x in d.values()):raise ValueError("nonfinite")
        rows.append((vals[0],d))
    ns,nn=int(h["nSoilLayerData"]),int(h["nSnowLayerData"])
    if (ns,nn)!=(32,26) or len(rows)!=ns+nn:raise ValueError("layer inventory")
    # SNO bottom-up; H11 top-down. Soil is excluded explicitly, not reclassified.
    layers=[];provenance=[];depth=0.
    for stamp,d in reversed(rows[ns:]):
        z=d["Layer_Thick"];temp=d["T"]-273.15
        vi,vw,vair=d["Vol_Frac_I"],d["Vol_Frac_W"],d["Vol_Frac_V"]
        if not (z>0 and -50<=temp<=0 and all(0<=x<=1 for x in (vi,vw,vair))):
            raise ValueError("phase geometry")
        if any(d[k]!=0 for k in ("Vol_Frac_IR","Vol_Frac_CIR","Vol_Frac_WP","Vol_Frac_S","mass_hoar")):
            # mass_hoar is an auxiliary SNOWPACK diagnostic, retained below, not added to bulk mass.
            if any(d[k]!=0 for k in ("Vol_Frac_IR","Vol_Frac_CIR","Vol_Frac_WP","Vol_Frac_S")):
                raise ValueError("unsupported phase reservoir")
        if abs(vi+vw+vair-1)>2e-6 or (vw>0 and temp!=0):
            raise ValueError("phase closure")
        ice=ICE_DENSITY*vi*z;water=WATER_DENSITY*vw*z
        row={"mass_kg_m2":ice+water,"depth_m":z,"conductivity_w_m_k":conductivity(ice/z),
             "enthalpy_j_m2":ice*CI*temp+water*LF}
        got=diagnose(row)
        if abs(got["ice_kg_m2"]-ice)>1e-10 or abs(got["liquid_kg_m2"]-water)>1e-10 or abs(got["temperature_c"]-temp)>1e-10:
            raise ArithmeticError("initial state reconstruction")
        layers.append(row)
        provenance.append({"source_layer_timestamp":stamp,"depth_top_m":depth,"depth_bottom_m":depth+z,
                           "raw_sno_fields":d,"ssa_measured_m2_kg":None,
                           "conductivity_origin":"YEN_DENSITY_HYPOTHESIS","phase_origin":"SNOWPACK_INITIALIZER"})
        depth+=z
    if abs(depth-float(h["HS_Last"]))>1e-9:raise ValueError("height identity")
    _,_,lim=geometry(layers)
    return layers,provenance,{"soil_excluded":ns,"snow_layers":nn,"depth_m":depth,
        "mass_mm":totals(layers)[0],"enthalpy_j_m2":totals(layers)[1],"initial_explicit_limit_s":lim,
        "source_profile_utc":utc(START),"conductivity":"Yen 1981 density-only, 2.22362*(rho/1000)^1.885; fixed by initial layer; not measured"}

def number(node,path,unit):
    v=node.find(path,NS)
    if v is None or v.get("uom")!=unit:raise ValueError("CAAML units "+path)
    return float(v.text)

def interp(points,z):
    for (a,x),(b,y) in zip(points,points[1:]):
        if a-1e-10<=z<=b+1e-10:return x+(y-x)*(z-a)/(b-a)
    raise ValueError("depth outside observed profile")

def manual(raw,layers,prov):
    root=ET.fromstring(raw)
    t=root.find(".//c:recordTime/c:TimeInstant/c:timePosition",NS)
    if t is None or datetime.fromisoformat(t.text)!=START.replace(tzinfo=LOCAL):
        raise ValueError("CAAML timestamp")
    m=root.find(".//c:SnowProfileMeasurements",NS)
    if m is None or m.get("dir")!="top down":raise ValueError("CAAML direction")
    depth=number(m,"c:profileDepth","cm")/100
    swe=number(m,"c:snowPackCond/c:hS/c:Components/c:waterEquivalent","kgm-2")
    tp=[(number(x,"c:depth","cm")/100,number(x,"c:snowTemp","degC")) for x in m.findall("c:tempProfile/c:Obs",NS)]
    dr=[(number(x,"c:depthTop","cm")/100,number(x,"c:thickness","cm")/100,number(x,"c:density","kgm-3")) for x in m.findall("c:densityProfile/c:Layer",NS)]
    if not tp or any(b[0]<=a[0] for a,b in zip(tp,tp[1:])):raise ValueError("temperature depths")
    pairs=[(diagnose(l)["temperature_c"],interp(tp,(p["depth_top_m"]+p["depth_bottom_m"])/2)) for l,p in zip(layers,prov)]
    dens=[]
    for start,length,rho in dr:
        overlap=[max(0.,min(p["depth_bottom_m"],start+length)-max(p["depth_top_m"],start)) for p in prov]
        covered=math.fsum(overlap)
        if abs(covered-length)>1e-9:raise ValueError("density overlap")
        est=math.fsum(l["mass_kg_m2"]/l["depth_m"]*d for l,d in zip(layers,overlap))/length
        dens.append({"top_m":start,"depth_m":length,"observed_density_kg_m3":rho,"sno_bulk_density_kg_m3":est})
    return {"record_utc":utc(START),"record_original_label":t.text,"manual_depth_m":depth,"manual_swe_mm":swe,
        "manual_temperatures":tp,"density_observations":dens,
        "sno_minus_manual_swe_mm":totals(layers)[0]-swe,
        "midpoint_temperature_reconstruction":metric(pairs),
        "interpretation":"Initialization consistency only, not independent predictive validation. SNO density is reconstructed, not 26 direct observations."}

def series(files,name,width):
    lines=files[name].decode("utf-8-sig").strip().splitlines()
    out=[]
    for x in lines[1:]:
        v=x.split()
        if len(v)!=width+1:raise ValueError("instrument field count")
        t=datetime.strptime(v[0],"%Y-%m-%d-%H-%M")
        vals=[float(k) for k in v[1:]]
        if out and t<=out[-1][0]:raise ValueError("instrument order")
        out.append((t,[v if math.isfinite(v) else None for v in vals]))
    return {"header":lines[0],"records":len(out),"first_label":out[0][0].isoformat(),"last_label":out[-1][0].isoformat(),
        "valid_per_column":[sum(v[i] is not None for _,v in out) for i in range(width)],
        "cadences_seconds":dict(collections.Counter(str((b[0]-a[0]).total_seconds()) for a,b in zip(out,out[1:]))),
        "timezone":"UNKNOWN_IN_FILE_AND_README","sha256":sha(files[name])}

def replay(seq,initial,dt,phase,*,forcing_fn=forcing):
    layers=[dict(l) for l in initial];m0,e0=totals(layers)
    external=[];mass_flux=[];runoff=[];points=[];status="COMPLETE";elapsed=0
    lim_min=math.inf
    for (_,a),(end,b) in zip(seq,seq[1:]):
        if not valid(a) or not valid(b):
            status="FORCING_REJECTED";break
        fa,fb=forcing_fn(a,2540.),forcing_fn(b,2540.)
        for off in range(0,1800,dt):
            _,_,lim=geometry(layers)
            lim_min=min(lim_min,lim)
            if dt>lim:
                status="UNKNOWN_TIMESTEP_LIMIT";break
            f=(off+dt/2)/1800
            met={k:fa[k]+(fb[k]-fa[k])*f for k in fa}
            sw=a["ISWR"]+(b["ISWR"]-a["ISWR"])*f
            lw=a["ILWR"]+(b["ILWR"]-a["ILWR"])*f
            p=b["PSUM"]*dt/1800
            q=step(layers,met,sw,lw,p*phase,p*(1-phase),dt)
            if q["status"]!="COMPLETE":
                status=q["status"];break
            layers=q["layers"];elapsed+=dt
            external.append(q["external_j_m2"])
            mass_flux.append(q["snow"]+q["rain"]+q["vapor"]-q["runoff"])
            runoff.append(q["runoff"])
        if status!="COMPLETE":break
        sk=skin(layers,fb,b["ISWR"],b["ILWR"],dt)
        points.append({"utc":utc(end),"skin_c":sk["skin_c"] if sk else None,
            "obs_tss_c":None if b["TSS"] is None else b["TSS"]-273.15,
            "hs_m":math.fsum(l["depth_m"] for l in layers),"automatic_hs_m":b["HS"],
            "swe_mm":totals(layers)[0],"runoff_cumulative_mm":math.fsum(runoff)})
    mf,ef=totals(layers)
    mr=mf-m0-math.fsum(mass_flux);er=ef-e0-math.fsum(external)
    if abs(mr)>1e-8 or abs(er)>1e-5:raise ArithmeticError("trajectory conservation")
    return {"status":status,"elapsed_seconds":elapsed,"planned_seconds":(len(seq)-1)*1800,"dt_seconds":dt,
        "phase_snow_fraction":phase,"points":points,"last_completed_state":layers,
        "mass_residual":mr,"energy_residual":er,"min_pre_step_stability_limit_seconds":lim_min if math.isfinite(lim_min) else None}

def run(raw,files):
    layers,prov,info=parse_sno(files[SNO])
    obs=manual(files[CAAML],layers,prov)
    _,_,rows=observations(raw);idx={t:i for i,(t,_) in enumerate(rows)}
    i=idx[START];seq=rows[i:i+49]
    if len(seq)!=49 or any(b[0]-a[0]!=STEP for a,b in zip(seq,seq[1:])):raise ValueError("forcing support")
    first=seq[0][1]
    result=[replay(seq,layers,dt,phase) for dt in (30,15) for phase in (1.,.5,0.)]
    for q in result:
        for nh in (3,24):
            ps=q["points"][:nh*2]
            pp=[(x["skin_c"],x["obs_tss_c"]) for x in ps if x["skin_c"] is not None and x["obs_tss_c"] is not None]
            q[f"first_{nh}h"]={"planned":nh*2,"common":len(pp),"tss":metric(pp),
                "persistence":metric([(first["TSS"]-273.15,o) for _,o in pp])}
    return {"schema":"geo-obs-wfj-sno-native-stratigraphy-shadow/0.1","source_sha256":sha(raw),"instrument_archive_sha256":ZIP,
        "member_sha256":PINS,"initial_state":info,"layers":layers,"provenance":prov,"manual_profile":obs,
        "initial_automatic_hs_m":first["HS"],"initial_automatic_tss_c":first["TSS"]-273.15,
        "initial_hs_difference_m":info["depth_m"]-first["HS"],
        "thermistors":series(files,"data/SnowTemperature/Tsnow_WFJ_20170301-20170415.txt",6),
        "gpr":series(files,"data/WaterFront/WaterFrontHeight_WFJ_20170304-20170408.txt",1),
        "replays":result,"limitations":["Manual profile/SNO initialize same episode; not independent validation.",
            "No SSA inferred from grain radius, no soil conduction, compaction, preferential flow or forced HS/TSS. Fixed conductivity proxy and bulk top-layer deposition.",
            "H11 gravity routing and constant albedo 0.8; three phase sensitivities, no phase selection.",
            "Automatic HS differs from manual geometry; keep both without adjustment. TSS metrics nominal label descriptive only.",
            "Thermistors and GPR start in March; no extrapolation of January replay or unverified timezone join."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    assert conductivity(100)>0 and conductivity(300)>conductivity(100)
    assert interp([(0.,-2.),(.1,0.)],.05)==-1.

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--archive")
    p.add_argument("--instruments");p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    archive,files=original(a.instruments)
    # verify all capture receipts against bytes using a temporary local file, not a second API call
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"original.zip";path.write_bytes(archive);verified(path)
    d=run(source(a.archive),files);d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    print("WFJ SNO initial",d["initial_state"],d["manual_profile"],"automatic HS",d["initial_automatic_hs_m"])
    print("WFJ instruments",d["thermistors"],d["gpr"])
    for q in d["replays"]:
        print("WFJ SNO replay",{k:v for k,v in q.items() if k not in ("points","last_completed_state")})
    print("WFJ SNO receipt",d["sha256_receipt"])
if __name__=="__main__":main()
