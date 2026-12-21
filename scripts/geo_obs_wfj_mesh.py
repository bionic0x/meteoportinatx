"""Dependency-free conservative layer refinement, shared by WFJ shadow experiments."""
import math
from alp_h11_layer_enthalpy import geometry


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
