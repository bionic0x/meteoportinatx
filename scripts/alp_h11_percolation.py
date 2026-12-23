"""H11-E4a: conservative instantaneous gravity cascade, conditional only."""
import argparse
import json
import math
from pathlib import Path

from alp_h11_layer_enthalpy import diagnose, WATER_DENSITY
from alp_h11_dry_conduction import finite
from geo05_grandvalira_liquid_retention import CI, LF, state
from geo05_snow_density_volume import ICE_DENSITY


def cascade(layers, caps):
    """Redistribute excess liquid at 0 C downward; fixed layer geometry.
    Caps are liquid fractions of post-drain total mass. This is a bucket
    cascade, not a time-resolved hydraulic law. No lateral flux or rain input.
    Invalid final ice geometry rejects the entire transaction.
    """
    if not isinstance(layers,(list,tuple)) or not 1<=len(layers)<=100:
        raise ValueError("one to 100 layers required")
    if len(caps)!=len(layers) or not all(finite(c) and 0<=c<1 for c in caps):
        raise ValueError("one valid retention fraction per layer required")
    initial=[diagnose(x) for x in layers]
    incoming=0.
    result,ledger=[],[]
    for i,(layer,cap,d0) in enumerate(zip(layers,caps,initial)):
        m0,e0=layer["mass_kg_m2"],layer["enthalpy_j_m2"]
        m,e=m0+incoming,e0+incoming*LF
        ice,liquid,_=state(m,e)
        pore=layer["depth_m"]-ice/ICE_DENSITY
        if pore< -1e-12:
            return {"status":"UNKNOWN_ICE_VOLUME","layers":None,"diagnostics":None,
                    "drain_kg_m2":None,"reason_layer":i}
        pore=max(0.,pore)
        # Removal of liquid at 0 C leaves ice mass unchanged.
        overflow=max(0.,(liquid-cap*m)/(1-cap),liquid-pore*WATER_DENSITY)
        overflow=min(liquid,overflow)
        mn,en=m-overflow,e-overflow*LF
        candidate={**layer,"mass_kg_m2":mn,"enthalpy_j_m2":en}
        try:
            d=diagnose(candidate)
        except ValueError:
            return {"status":"UNKNOWN_FINAL_PHASE_DOMAIN","layers":None,"diagnostics":None,
                    "drain_kg_m2":None,"reason_layer":i}
        if d["liquid_kg_m2"]>cap*mn+1e-8:
            raise ArithmeticError("post-drain retention violated")
        mr=mn-m0-incoming+overflow
        er=en-e0-(incoming-overflow)*LF
        refreeze=d["ice_kg_m2"]-d0["ice_kg_m2"]
        if refreeze< -1e-8 or abs(mr)>1e-8 or abs(er)>1e-5:
            raise ArithmeticError("layer cascade conservation failed")
        result.append(candidate)
        ledger.append({"layer":i,"incoming_liquid_kg_m2":incoming,
                       "outgoing_liquid_kg_m2":overflow,
                       "refreeze_kg_m2":max(0.,refreeze),
                       "mass_residual_kg_m2":mr,"energy_residual_j_m2":er})
        incoming=overflow
    drain=incoming
    mass=math.fsum(b["mass_kg_m2"]-a["mass_kg_m2"] for a,b in zip(layers,result))+drain
    energy=math.fsum(b["enthalpy_j_m2"]-a["enthalpy_j_m2"] for a,b in zip(layers,result))+LF*drain
    if abs(mass)>1e-8 or abs(energy)>1e-5:
        raise ArithmeticError("column cascade conservation failed")
    diagnostics=[diagnose(x) for x in result]
    return {"status":"CONDITIONAL_INSTANTANEOUS_CASCADE","layers":result,"diagnostics":diagnostics,
            "ledger":ledger,"drain_kg_m2":drain,"drain_enthalpy_j_m2":LF*drain,
            "refreeze_kg_m2":math.fsum(x["refreeze_kg_m2"] for x in ledger),
            "mass_residual_kg_m2":mass,"energy_residual_j_m2":energy}


def replay():
    # 100 mm total SWE. Only top layer starts wet; bottom initially cold.
    rows=[]
    for cold in (-2.,-5.,-10.):
        layers=[{"mass_kg_m2":20.,"depth_m":.1,"conductivity_w_m_k":.15,"enthalpy_j_m2":4*LF},
                {"mass_kg_m2":30.,"depth_m":.1,"conductivity_w_m_k":.25,"enthalpy_j_m2":0.},
                {"mass_kg_m2":50.,"depth_m":.15,"conductivity_w_m_k":.4,"enthalpy_j_m2":50*CI*cold}]
        for cap in (.01,.02,.05,.08):
            row=cascade(layers,[cap]*3)
            if row["status"]!="CONDITIONAL_INSTANTANEOUS_CASCADE":
                raise ArithmeticError("benchmark cascade rejected")
            # A second pass with no external heat or water must be idempotent.
            again=cascade(row["layers"],[cap]*3)
            if again["status"]!=row["status"] or again["drain_kg_m2"]>1e-8:
                raise ArithmeticError("cascade idempotence failed")
            rows.append({"basal_initial_temp_c":cold,"cap":cap,
                         "initial_layers":layers,**row})
    return {"schema":"alp-h11-instantaneous-cascade/1","operational":False,"calibrated":False,
            "forcing":"SYNTHETIC","trials":rows,
            "limitations":["Instantaneous gravity overflow; no hydraulic conductivity, travel time, preferential flow or capillary barriers.",
                           "Fixed layer geometry; no compaction, infiltration from outside, lateral flow or surface energy coupling.",
                           "Retention fractions are hypotheses, not a calibrated water transport law."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=replay()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"trials":len(result["trials"]),
        "max_mass_residual":max(abs(x["mass_residual_kg_m2"]) for x in result["trials"]),
        "max_energy_residual":max(abs(x["energy_residual_j_m2"]) for x in result["trials"])}))
