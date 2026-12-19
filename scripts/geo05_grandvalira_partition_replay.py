#!/usr/bin/env python3
"""Archived provider solar partition on frozen Grandvalira terrain; experimental."""
import argparse
import json
import statistics
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from alp_microclimate import finite
from geo05_grandvalira_native_coverage import sha
from geo05_grandvalira_partition import axis, radiation, classify, MODELS, FIELDS, TIMES
from geo05_grandvalira_shadow import solar_terms, RADII, EXPECTED_AZ

FILES = {
    "forcing": ("grandvalira-paired-forcing-50471532961.zip", "819d119bef8394cd8c8a48b0e38a67df6edabe670045f56e8ca8284e2dbbe4c4"),
    "thermal": ("grandvalira-thermal-replay-50322625501.zip", "62ddb360a1d8ee0058317be7e8b59de0cba2b1c44f90f324c700c6d12ce1a5aa"),
    "horizons": ("grandvalira-horizons-50474709033.zip", "40a13ef5f34ce339b87aeeeec1409c4a1aaf175753ab6937db1231cdae6f51d7"),
    "sky": ("grandvalira-tilted-sky-50478625211.zip", "5fb59cc681d8e1d4b09b845ef8407e5c298c66a249a5879b7fccaf12b76ab794"),
    "partition": ("grandvalira-radiation-partition-50480979539.zip", "a96473d6212a3c85738de48c2e053f052f74f4c5111739a06ac8a31243e7ca21"),
}
KEYS=("open","direct_only_5km","direct_diffuse_5km","direct_diffuse_10km")


def read_row(z,receipt,model,cell):
    c=receipt["models"][model]["cells"].get(cell,{})
    if "response_sha256" not in c:
        return None
    raw=z.read(f"{model}-{cell.replace(':','-')}.json")
    if sha(raw)!=c["response_sha256"]:
        raise ValueError("Raw digest mismatch")
    row=json.loads(raw)
    return row,axis(row)


def flux(g,d,f,n,geo,sky):
    h,u,v=geo
    if g==0:
        return (0.,0.,0.,0.,0.)
    if h<=0 or (d>0 and (h<.05 or d/h>1415)):
        return None
    # Inferred effective within-hour DNI preserves the provider horizontal beam.
    # Returned DNI is separately compared, not multiplied into a second beam term.
    eff=d/h
    open_sky=sky["open_tilted_view"]
    ground=g*.8*(1-open_sky)
    base=eff*u+f*open_sky+ground
    direct=eff*v["5000_linear"]+f*open_sky+ground
    full5=eff*v["5000_linear"]+f*sky["visible_view"]["5000_linear"]+ground
    full10=eff*v["10000_linear"]+f*sky["visible_view"]["10000_linear"]+ground
    if not -1e-8<=full10<=full5+1e-8 or not full5<=direct+1e-8 or direct>base+1e-8:
        raise ValueError("Non-monotonic projection")
    return base,direct,full5,full10,n*h-d


def run(root):
    z={}
    try:
        for k,(name,digest) in FILES.items():
            p=root/name
            if sha(p.read_bytes())!=digest:
                raise ValueError("Archive digest mismatch "+k)
            z[k]=zipfile.ZipFile(p)
            if z[k].testzip() is not None:
                raise ValueError("CRC mismatch "+k)
        load=lambda k,name:json.loads(z[k].read(name))
        old=load("forcing","receipt.json")
        new=load("partition","receipt.json")
        planraw=z["thermal"].read("thermal-plan.json")
        plan=json.loads(planraw)
        hz=load("horizons","horizons.json")
        sky=load("sky","tilted-sky.json")
        if new["source_sha256"]!=FILES["forcing"][1] or old["plan_sha256"]!=new["plan_sha256"] or sha(planraw)!=old["plan_sha256"]:
            raise ValueError("Plan mismatch")
        if any(sky["source_sha256"][k]!=FILES[k][1] for k in ("forcing","thermal","horizons")) or sky["source_sha256"]["terrain"]!=hz["source_sha256"]["terrain"] or sky["source_sha256"]["plan"]!=sha(planraw):
            raise ValueError("Sky provenance mismatch")
        if hz["azimuth_deg"]!=EXPECTED_AZ or hz["radii_m"]!=list(RADII):
            raise ValueError("Invalid horizon axes")
        hs={s["osm_id"]:s for s in hz["assets"]}
        vs={s["osm_id"]:s for s in sky["geometry"]["assets"]}
        assets=[s for s in plan["samples"] if s["kind"]=="cannon"]
        groups=defaultdict(list)
        geos={}
        if len(assets)!=573 or len(hs)!=573 or len(vs)!=573 or set(hs)!=set(vs) or set(hs)!={s["osm_id"] for s in assets}:
            raise ValueError("Inventory mismatch")
        for s in assets:
            k=s["osm_id"]
            h,v=hs[k],vs[k]
            if any(abs(s[x]-h[x])>1e-7 for x in ("lat","lon")) or abs(s["z_m"]-h["archived_relief_z_m"])>1e-7:
                raise ValueError("Coordinate mismatch")
            for radius in RADII:
                a=h["radii"][str(radius)]["horizon_deg"]
                if len(a)!=72 or any(not finite(x) or not 0<=x<=90 for x in a):
                    raise ValueError("Missing horizon")
            s.update(slope=v["slope_deg"],aspect=v["aspect_deg"])
            geos[k]=[solar_terms(s,t,h["radii"]) for t in TIMES]
            groups[s["cell"]].append(k)
        out={"schema":"geo05-partition-replay/1","operational":False,"hours":72,
             "start_utc":TIMES[0].isoformat(),"source_sha256":{k:x[1] for k,x in FILES.items()},
             "models":{},"longwave":None,"actual_melt":None,
             "method":"Matched grid/cycle/GHI, provider horizontal beam/DHI, effective constant DNI geometry, 5/10 km linear, ground reflectance 0.8; no observed flux"}
        for m in MODELS:
            c=Counter()
            sums=[0.]*4
            resid=[]
            fractions=[]
            if old["models"][m]["requested_cycle"]!=new["models"][m]["requested_cycle"]:
                raise ValueError("Cycle mismatch")
            for cell,ids in groups.items():
                o=read_row(z["forcing"],old,m,cell)
                p=read_row(z["partition"],new,m,cell)
                if o is None or p is None:
                    continue
                ro,io=o
                rp,ip=p
                if any(not finite(ro.get(k)) or not finite(rp.get(k)) or abs(ro[k]-rp[k])>1e-6 for k in ("latitude","longitude","elevation")):
                    continue
                for j,t in enumerate(TIMES):
                    if t not in io or t not in ip:
                        continue
                    vals=[radiation(rp,m,ip[t],k) for k in FIELDS]
                    g,d,f,n=vals
                    og=radiation(ro,m,io[t],FIELDS[0])
                    if og is None or classify(*vals)!="PASS" or abs(og-g)>.01:
                        continue
                    c["matched_cell_hours"]+=1
                    c["matched_cannon_hours"]+=len(ids)
                    if g>0:
                        fractions.append(d/g)
                        c["positive_matched_cell_hours"]+=1
                    for k in ids:
                        result=flux(*vals,geos[k][j],vs[k])
                        if result is None:
                            c["projection_rejected"]+=1
                            continue
                        c["known"]+=1
                        c["positive_known"]+=int(g>0)
                        for i in range(4):
                            sums[i]+=result[i]*.0036
                        if g>0:
                            resid.append(abs(result[4]))
            out["models"][m]={"counts":dict(c),"expected_cannon_hours":573*72,
                "median_direct_fraction_positive_cell_hours":statistics.median(fractions) if fractions else None,
                "median_abs_dni_geometry_residual_w_m2":statistics.median(resid) if resid else None,
                "sample_energy_sums_mj_m2":dict(zip(KEYS,sums)) if c["known"] else None,
                "relative_reductions":{k:1-v/sums[0] if sums[0]>0 else None for k,v in zip(KEYS[1:],sums[1:])}}
        return out
    finally:
        for a in z.values():
            a.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=run(a.root)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print(json.dumps(d["models"]))
