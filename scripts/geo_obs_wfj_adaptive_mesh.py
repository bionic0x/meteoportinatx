"""Frozen initial-mesh sensitivity; not dynamic AMR or a calibrated model."""
import argparse
import io
import json
import math
from pathlib import Path
import subprocess
import zipfile
from datetime import datetime, timedelta

from alp_h11_layer_enthalpy import geometry
from geo_obs_wfj_refinement_aggregate import comparison

FIELDS = {"depth_m", "mass_kg_m2", "enthalpy_j_m2", "conductivity_w_m_k"}
REFERENCE_ART = 17370318093
REFERENCE_ZIP = "6893f34ab318b7d45c4bdc78eb6767d875d7a45f0d7a36a89e85f73de813d243"
REFERENCE_PIN = "e987a4e06aa3cdc3ff6af1de438f25782c1e354bf6710eeaf2d2537d2849d2c4"


def adapt_initial(layers, target):
    """Allocate subcells to initial thickness and adjacent thermal/phase gradients.

    Original interfaces remain intact, state is piecewise constant, no
    interpolation, fit, dynamic refinement or change in permeability.
    """
    if any(set(x) != FIELDS for x in layers):
        raise ValueError("untagged native layers required")
    diagnostics, _, _ = geometry(layers)
    if type(target) is not int or not len(layers) <= target <= min(100, 8*len(layers)):
        raise ValueError("target outside budget")
    liquid = [d["liquid_kg_m2"]/x["mass_kg_m2"] for x,d in zip(layers,diagnostics)]
    temp = [d["temperature_c"] for d in diagnostics]
    # Explicit uncalibrated monitor: 1 K and 0.01 mass fraction scales.
    weights = []
    for i,x in enumerate(layers):
        neighbors = [j for j in (i-1,i+1) if 0 <= j < len(layers)]
        grad = max((abs(temp[i]-temp[j]) + 100*abs(liquid[i]-liquid[j])
                    for j in neighbors), default=0.)
        weights.append(x["depth_m"]*(1+min(grad,5.)))
    counts = [1]*len(layers)
    for _ in range(target-len(layers)):
        i = max((i for i,n in enumerate(counts) if n < 8),
                key=lambda i:(weights[i]/counts[i],-i))
        counts[i] += 1
    out = []
    for layer,n in zip(layers,counts):
        out.extend([{**layer, **{k:layer[k]/n for k in ("depth_m","mass_kg_m2","enthalpy_j_m2")}}
                    for _ in range(n)])
    geometry(out)
    closure = {k:math.fsum(x[k] for x in out)-math.fsum(x[k] for x in layers)
               for k in ("depth_m","mass_kg_m2","enthalpy_j_m2")}
    closure["series_resistance"] = math.fsum(x["depth_m"]/x["conductivity_w_m_k"] for x in out)-math.fsum(x["depth_m"]/x["conductivity_w_m_k"] for x in layers)
    if abs(closure["depth_m"])>1e-10 or abs(closure["mass_kg_m2"])>1e-8 or abs(closure["enthalpy_j_m2"])>1e-7 or abs(closure["series_resistance"])>1e-10:
        raise ArithmeticError("mesh closure")
    return out, {"counts":counts,"weights":weights,"closure":closure,"target":target}


def original_reference():
    import geo_obs_wfj_continuous_memory as m
    raw = subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{REFERENCE_ART}/zip"],
                         check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=26123 or m.sha(raw)!=REFERENCE_ZIP:
        raise ValueError("reference ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):
            raise ValueError("reference CRC")
        doc=json.loads(z.read("wfj-continuous-sensitivity-mesh_51-shadow.json"))
    if doc.pop("sha256_receipt")!=REFERENCE_PIN or m.sha(m.canonical(doc))!=REFERENCE_PIN:
        raise ValueError("reference receipt")
    if doc["experiment"]!="sensitivity-mesh_51" or any(doc[k] is not False for k in ("physical_validation","operational","ledger_eligible")):
        raise ValueError("reference scope")
    return doc


def run(case):
    import geo_obs_wfj_continuous_memory as m
    reference=original_reference()
    _,files=m.s.original(None)
    raw=m.s.source(None)
    profiles=m.p.frozen()
    previous=m.prior()
    _,_,rows=m.s.observations(raw)
    state=next(x for x in profiles["profiles"] if x["date"]=="20170330")["states"][0]
    profile=next(x for x in profiles["profiles"] if x["date"]=="20170330")
    if m.sha(files[profile["member"]])!=state["sha256"]:
        raise ValueError("profile identity")
    start=datetime.fromisoformat(state["fixed_utc_plus_one_label"])
    end=start+timedelta(days=1)
    seq,audit=m.forcing(rows,start,end)
    if any(v["PSUM"]!=0 for _,v in seq):
        raise ValueError("zero PSUM March30")
    base,old=reference["result"]["runs"]
    native=next(x for x in previous["runs"] if x["policy"]=="LATERAL")
    expected={"policy":"FROZEN_LATERAL_17","fraction":.1,"mesh_factor":1,"dt_max":30.,"cfl":.4,**{k:v for k,v in native.items() if k!="policy"}}
    if (reference["source_sha256"]!=m.sha(raw) or reference["prior_spring_receipt"]!=m.p.PIN
            or reference["prior_preferential_receipt"]!=m.PIN or reference["result"]["forcing_audit"]!=audit
            or base!=expected or old["policy"]!="MESH_51" or old["initial_layer_count"]!=51
            or tuple(old[k] for k in ("fraction","dt_max","cfl"))!=(.1,15.,.2)
            or len(state["layers"])!=17):
        raise ValueError("reference support mismatch")
    if case=="MESH_68":
        layers=m.sp.refine(state["layers"],4)
        mesh={"counts":[4]*17,"target":68}
    elif case=="ADAPTIVE_INITIAL_51":
        layers,mesh=adapt_initial(state["layers"],51)
    else:
        raise ValueError("unknown case")
    # execute receives a pre-split column; mesh_factor=1 records no further split.
    result=m.execute(seq,start,end,layers,case,fraction=.1,mesh=1,dt=15.,cfl=.2)
    result["initial_mesh_sha256"]=m.sha(m.canonical(layers))
    check=comparison("MESH_51",case,{"MESH_51":old,case:result})
    return {"schema":"wfj-initial-mesh-shadow/1","case":case,"initial_mesh":mesh,
            "source_sha256":m.sha(raw),"reference_artifact":REFERENCE_ART,
            "reference_receipt_sha256":REFERENCE_PIN,"forcing_audit":audit,
            "result":result,"comparison_to_uniform_51":check,"physical_validation":False,
            "operational":False,"ledger_eligible":False,"dynamic_amr":False,
            "limitations":["Same initial state and forcing; no calibrated refinement indicator.",
                           "No independent observation skill or proof of spatial convergence."]}


if __name__=="__main__":
    import geo_obs_wfj_continuous_memory as m
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case",choices=("MESH_68","ADAPTIVE_INITIAL_51"),required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    out=run(a.case)
    out["sha256_receipt"]=m.sha(m.canonical(out))
    with a.out.open("x",encoding="utf-8") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print(json.dumps({k:v for k,v in out.items() if k not in ("result","forcing_audit")},sort_keys=True))
