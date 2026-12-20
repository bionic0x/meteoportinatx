#!/usr/bin/env python3
"""Frozen March gravity pilot: conservative mesh splitting and basal-coordinate lateral exchange.
This is a numerical sensitivity, not calibrated snow permeability or a Richards solution."""
import argparse
import io
import json
import math
import subprocess
import zipfile
from pathlib import Path
from alp_h11_layer_enthalpy import diagnose, geometry
from alp_surface_energy import LF
from geo_obs_wfj_dual_domain_march import CASES, capacity, change, saturation, total
from geo_obs_wfj_dual_domain_cfl import simulate, frozen
from geo_obs_spatial_operator import canonical, sha

ART=17361303103
ZIP="bf7039222f976d5eb6822850eaa135092994ddafa2efb34d10c29a9a47cdb62d"
PIN="cd93bdaaafe85243cf18adb53216144c1a5b759ed7809334efef0a0cab19ccf1"
DURATION=1800.
CFL=(.4,.2)
THRESHOLDS=("0.1","1.0")

def frozen_cfl(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=37710 or sha(raw)!=ZIP:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("CRC")
        d=json.loads(z.read("wfj-dual-domain-cfl-shadow.json"))
    digest=d.pop("sha256_receipt")
    if digest!=PIN or sha(canonical(d))!=PIN:raise ValueError("receipt identity")
    return d

def refine(layers,factor):
    if type(factor)!=int or factor<1 or len(layers)*factor>100:raise ValueError("refinement domain")
    out=[{**x,"depth_m":x["depth_m"]/factor,"mass_kg_m2":x["mass_kg_m2"]/factor,
          "enthalpy_j_m2":x["enthalpy_j_m2"]/factor} for x in layers for _ in range(factor)]
    geometry(out)
    for k in ("depth_m","mass_kg_m2","enthalpy_j_m2"):
        if abs(math.fsum(x[k] for x in layers)-math.fsum(x[k] for x in out))>1e-8:
            raise ArithmeticError("refinement closure")
    if abs(math.fsum(x["depth_m"]/x["conductivity_w_m_k"] for x in layers)
           -math.fsum(x["depth_m"]/x["conductivity_w_m_k"] for x in out))>1e-10:
        raise ArithmeticError("resistance closure")
    return out

def heights(layers):
    # Both columns share a ground datum. Top surfaces can differ.
    top=math.fsum(x["depth_m"] for x in layers);out=[]
    for x in layers:
        low=top-x["depth_m"];out.append((max(0.,low),top));top=low
    return out

def lateral(columns,areas,dt,rate):
    """Piecewise-constant overlap remap. All requested exchanges computed
    from old liquid, scaled by donor and receiver capacities before application.
    No flow beyond shared geometry, no same-step cascade, no ice duplication."""
    if len(columns)!=2 or len(areas)!=2 or any(a<=0 for a in areas) or abs(sum(areas)-1)>1e-12 or not 0<dt<=300 or rate<0:
        raise ValueError("lateral domain")
    before=total(columns,areas,[0.,0.]);bounds=[heights(c) for c in columns]
    old=[[diagnose(x) for x in c] for c in columns]
    requests=[]
    for i,(lo,hi) in enumerate(bounds[0]):
        for j,(bot,top) in enumerate(bounds[1]):
            overlap=max(0.,min(hi,top)-max(lo,bot))
            if overlap<=1e-12:continue
            a,b=columns[0][i],columns[1][j]
            delta=saturation(a)-saturation(b)
            if delta==0:continue
            donor,receiver=(0,1) if delta>0 else (1,0)
            ids=(i,j);k=ids[donor];l=ids[receiver]
            liquid=old[donor][k]["liquid_kg_m2"]*areas[donor]
            demand=liquid*overlap/columns[donor][k]["depth_m"]*(-math.expm1(-rate*dt))*abs(delta)
            requests.append({"donor":donor,"donor_cell":k,"receiver":receiver,"receiver_cell":l,"overlap_m":overlap,"requested_kg_m2":demand})
    outgoing={};incoming={}
    for q in requests:
        a=(q["donor"],q["donor_cell"]);b=(q["receiver"],q["receiver_cell"]);v=q["requested_kg_m2"]
        outgoing[a]=outgoing.get(a,0.)+v;incoming[b]=incoming.get(b,0.)+v
    net=[[0.]*len(c) for c in columns]
    for q in requests:
        a=(q["donor"],q["donor_cell"]);b=(q["receiver"],q["receiver_cell"])
        available=old[a[0]][a[1]]["liquid_kg_m2"]*areas[a[0]]
        room=capacity(columns[b[0]][b[1]])*areas[b[0]]
        v=q["requested_kg_m2"]*min(1.,available/outgoing[a] if outgoing[a]>0 else 1.,room/incoming[b] if incoming[b]>0 else 1.)
        net[a[0]][a[1]]-=v;net[b[0]][b[1]]+=v;q["accepted_kg_m2"]=v
    new=[[change(x,v/a) for x,v in zip(c,ns)] for c,ns,a in zip(columns,net,areas)]
    for c in new:geometry(c)
    after=total(new,areas,[0.,0.])
    mr=after[0]-before[0];er=after[1]-before[1]
    if abs(mr)>1e-8 or abs(er)>1e-5:raise ArithmeticError("lateral closure")
    refreeze=math.fsum(areas[i]*(diagnose(x)["ice_kg_m2"]-old[i][j]["ice_kg_m2"])
                     for i,c in enumerate(new) for j,x in enumerate(c))
    return {"columns":new,"fluxes":requests,"net_matrix_to_preferential_mm":math.fsum(net[1]),
        "refrozen_increment_mm":refreeze,"mass_residual":mr,"energy_residual":er}

def overlap_benchmarks():
    wet={"depth_m":.2,"mass_kg_m2":60.,"enthalpy_j_m2":10*LF,"conductivity_w_m_k":.2}
    dry={"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":-50*2100*2,"conductivity_w_m_k":.2}
    rows=[]
    for split in (1,2,3):
        q=lateral([[wet],refine([dry],split)],(.9,.1),60.,1/1800)
        rows.append({"receiver_cells":split,**q})
    if any(abs(x["net_matrix_to_preferential_mm"]-rows[0]["net_matrix_to_preferential_mm"])>1e-10 for x in rows):
        raise ArithmeticError("overlap partition invariance")
    # Wet material above the shorter column must not enter the lower domain.
    short={**dry,"depth_m":.1,"mass_kg_m2":25.,"enthalpy_j_m2":dry["enthalpy_j_m2"]/2}
    q=lateral([[wet,dry],[short]],(.9,.1),60.,1/1800)
    if abs(q["net_matrix_to_preferential_mm"])>1e-12:raise ArithmeticError("nonoverlap leakage")
    rows.append({"case":"NO_OVERLAP_WET_LAYER",**q})
    return rows

def compare(rows):
    out=[]
    for n in (26,52,78):
        a,b=[next(x for x in rows if x["cells"]==n and x["cfl"]==c) for c in CFL]
        out.append({"cells":n,"crossings":[{"threshold":t,"difference_s":abs(a["crossing_seconds"][t]-b["crossing_seconds"][t])
                     if a["crossing_seconds"][t] is not None and b["crossing_seconds"][t] is not None else None} for t in THRESHOLDS],
            "runoff_difference_mm":abs(sum(a["runoff_mm_by_domain"])-sum(b["runoff_mm_by_domain"]))})
    a,b=[next(x for x in rows if x["cells"]==n and x["cfl"]==.2) for n in (52,78)]
    timing=[]
    for t in THRESHOLDS:
        x,y=a["crossing_seconds"][t],b["crossing_seconds"][t]
        diff=None if x is None or y is None else abs(x-y)
        timing.append({"threshold_mm":float(t),"52_cells_s":x,"78_cells_s":y,"difference_s":diff,
            "pass":diff is not None and diff<=30 and diff<=.05*y})
    qa,qb=sum(a["runoff_mm_by_domain"]),sum(b["runoff_mm_by_domain"])
    pass_mass=abs(qa-qb)<=.05 and abs(qa-qb)<=.02*qb
    time_ok=all(x["difference_s"] is not None and x["difference_s"]<=30 for q in out for x in q["crossings"])
    return {"temporal_at_each_mesh":out,"fine_spatial_crossings":timing,"fine_spatial_runoff_mm":[qa,qb],
        "status":"CONDITIONAL_SPATIAL_REFINEMENT_PASS" if all(x["status"]=="COMPLETE" for x in rows)
            and all(x["pass"] for x in timing) and pass_mass and time_ok else "UNKNOWN_OR_NOT_CONVERGED"}

def run(old,prior):
    profile=next(x for x in old["profiles"] if x["member"]==old["selected"])
    initial=profile["layers"];rows=[]
    for factor in (1,2,3):
        for cfl in CFL:
            if factor==1:
                p=next(x for x in prior["runs"] if x["case"]=="ISOLATED_36" and x["cfl"]==cfl)
                snap=next(x for x in p["history"] if x["seconds"]==DURATION)
                row={"status":p["status"],"cfl":cfl,"elapsed_seconds":DURATION,
                    "crossing_seconds":{t:x if x is not None and x<=DURATION else None for t,x in p["crossing_seconds"].items()},
                    "runoff_mm_by_domain":snap["runoff_mm_by_domain"],"history":[v for v in p["history"] if v["seconds"]<=DURATION],
                    "origin":"FROZEN_CFL_PREFIX"}
            else:
                row=simulate(refine(initial,factor),CASES["PREFERENTIAL_ISOLATED"],cfl,36.,duration=DURATION)
                row["origin"]="NEW_CONSERVATIVE_SPLIT"
            q={"cells":len(initial)*factor,**row};rows.append(q)
            print("WFJ spatial", {k:v for k,v in q.items() if k!="history"},flush=True)
    return {"schema":"geo-obs-wfj-dual-spatial-refinement/0.1","prior_cfl_receipt":PIN,
        "runs":rows,"comparison":compare(rows),"overlap_benchmarks":overlap_benchmarks(),
        "limitations":["Fixed piecewise-constant initial state split into 26/52/78 cells; no new observation or interpolation assumption.",
        "Same isolated preferential synthetic pulse rate for first 1800s; no model fit, no Richards solution.",
        "Lateral overlap is a standalone conservative liquid exchange pilot; no coupled vertical/lateral/thermal application yet.",
        "Refrozen increment is already counted in enthalpy state, not a physical ice lens or independent ice reservoir."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    assert len(overlap_benchmarks())==4

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--previous")
    p.add_argument("--cfl-archive");p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    d=run(frozen(a.previous),frozen_cfl(a.cfl_archive));d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    print("WFJ spatial comparison",d["comparison"])
    print("WFJ overlap",[{k:v for k,v in x.items() if k not in ("columns","fluxes")} for x in d["overlap_benchmarks"]])
    print("WFJ spatial receipt",d["sha256_receipt"])
if __name__=="__main__":main()
