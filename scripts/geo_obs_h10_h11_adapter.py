#!/usr/bin/env python3
"""Read-only, conservative spatial H10/H11 state adapters. No observation inversion."""
import argparse
import copy
import json
import math
from pathlib import Path

from alp_surface_energy import CI, LF, MAX_BULK_COLD_K
from alp_h11_layer_enthalpy import diagnose, geometry
from geo_obs_spatial_operator import canonical, is_sha, number, sha, support, utc, SPECS, values, MAX_CELLS

KINDS=("H10_BULK_SNAPSHOT","H11_LAYER_COLUMN")


def state(row):
    """Native snapshots only; a missing state is not a bare-ground state."""
    status=row["status"]
    if status=="MISSING":
        if row.get("state") is not None:
            raise ValueError("missing state must be null")
        return None
    if status=="BARE":
        if row.get("state") is not None:
            raise ValueError("bare state must not hide a snow pack")
        return dict(ice=0.,liquid=0.,enthalpy=0.,depth=0.,top_layer_temperature_c=None)
    if status!="SNOW":
        raise ValueError("unknown state")
    s=row["state"]
    if row["engine"]==KINDS[0]:
        ice,liq,cold=(s[k] for k in ("ice","liquid","cold_j_m2"))
        if not all(number(v) for v in (ice,liq,cold)) or ice<=0 or liq<0 or cold<0 or (liq>0 and cold>0) or cold>ice*CI*MAX_BULK_COLD_K:
            raise ValueError("invalid native H10 phase state")
        return dict(ice=ice,liquid=liq,enthalpy=liq*LF-cold,depth=None,
                    top_layer_temperature_c=None)
    if row["engine"]==KINDS[1]:
        layers=s["layers"]
        ds,_,_=geometry(layers)
        ice=math.fsum(x["ice_kg_m2"] for x in ds)
        liquid=math.fsum(x["liquid_kg_m2"] for x in ds)
        enthalpy=math.fsum(x["enthalpy_j_m2"] for x in layers)
        mass=math.fsum(x["mass_kg_m2"] for x in layers)
        if not math.isclose(ice+liquid,mass,rel_tol=0,abs_tol=1e-8):
            raise ValueError("layer mass closure")
        return dict(ice=ice,liquid=liquid,enthalpy=enthalpy,
                    depth=math.fsum(x["depth_m"] for x in layers),
                    top_layer_temperature_c=diagnose(layers[0])["temperature_c"])
    raise ValueError("unknown native engine")


def adapt(doc):
    if (doc.get("schema")!="geo-obs-distributed-snow-state/0.1" or doc.get("operational") is not False
        or doc.get("ledger_eligible") is not False or type(doc.get("is_synthetic")) is not bool):
        raise ValueError("explicit shadow distributed state required")
    if not is_sha(doc.get("source_sha256")) or not is_sha(doc.get("partition_sha256")):
        raise ValueError("source and externally prepared spatial partition identity required")
    cells,sh=support(doc["support"])
    if doc.get("support_sha256")!=sh:
        raise ValueError("support identity mismatch")
    if doc.get("native_resolution_m") is None or not number(doc["native_resolution_m"]) or doc["native_resolution_m"]<=0 or doc["native_resolution_m"]>doc["support"]["working_resolution_m"]:
        raise ValueError("invalid spatial support; no false downscaling")
    issued,frozen,start,end=(utc(doc[k]) for k in ("issued_utc","frozen_utc","valid_start_utc","valid_end_utc"))
    if not issued<=frozen<=start or start!=end:
        raise ValueError("requires frozen instantaneous state; no interval or hindsight substitution")
    if not isinstance(doc["subcells"],list) or not 0<len(doc["subcells"])<=MAX_CELLS:
        raise ValueError("partition budget")
    # Bind geometry partition, not state values, to independently supplied digest.
    partition=[{k:x[k] for k in ("cell_id","subcell_id","area_m2")} for x in doc["subcells"]]
    if sha(canonical(partition))!=doc["partition_sha256"]:
        raise ValueError("partition digest mismatch")
    groups={k:[] for k in cells}
    seen=set()
    for row in doc["subcells"]:
        key=(row["cell_id"],row["subcell_id"])
        a=row["area_m2"]
        if key in seen or key[0] not in groups or not isinstance(key[1],str) or not key[1] or not number(a) or a<=0 or row["engine"] not in KINDS:
            raise ValueError("invalid or duplicate subcell")
        seen.add(key)
        groups[key[0]].append((a,state(row)))
    out=[]
    for key,(area,eligible) in cells.items():
        g=groups[key]
        if not math.isclose(math.fsum(a for a,_ in g),area,rel_tol=1e-10,abs_tol=1e-6):
            raise ValueError("subcell partition does not close; represent missing explicitly")
        known=math.fsum(a for a,s in g if s is not None)
        ice=math.fsum(a*s["ice"] for a,s in g if s is not None)
        liquid=math.fsum(a*s["liquid"] for a,s in g if s is not None)
        energy=math.fsum(a*s["enthalpy"] for a,s in g if s is not None)
        complete=math.isclose(known,area,rel_tol=1e-10,abs_tol=1e-6)
        out.append({"cell_id":key,"eligible":eligible,"area_m2":area,"known_area_m2":known,
                    "known_coverage_pct":100*known/area,"known_ice_mass_kg":ice,
                    "known_liquid_mass_kg":liquid,"known_enthalpy_j":energy,
                    "full_support_swe_kg_m2":(ice+liquid)/area if complete else None,
                    "full_support_enthalpy_j_m2":energy/area if complete else None,
                    "full_support_liquid_kg_m2":liquid/area if complete else None})
    return {"schema":"geo-obs-h10-h11-spatial-state/0.1","status":"STATE_DIAGNOSTIC_ONLY",
            "support_sha256":sh,"partition_sha256":doc["partition_sha256"],
            "source_sha256_asserted":doc["source_sha256"],"is_synthetic":doc["is_synthetic"],
            "issued_utc":doc["issued_utc"],"frozen_utc":doc["frozen_utc"],
            "valid_start_utc":doc["valid_start_utc"],"valid_end_utc":doc["valid_end_utc"],
            "operational":False,"ledger_eligible":False,"assimilation":False,
            "cells":out,"known_mass_kg":math.fsum(x["known_ice_mass_kg"]+x["known_liquid_mass_kg"] for x in out),
            "known_enthalpy_j":math.fsum(x["known_enthalpy_j"] for x in out),
            "source_validation":"Caller must independently verify original model snapshot and geometric overlap bytes; input pin not scientific truth.",
            "observation_forward_field":None,
            "blocked_direct_conversions":["SWE_TO_FSC","LIQUID_TO_SWS","BULK_OR_LAYER_TEMP_TO_LST","SWE_TO_NDSI","NDSI_TO_ALBEDO"]}


def external_forward(doc, field):
    """Pass only separately supplied forward outputs on exactly the same support.
    Never derive a satellite quantity from bulk state or use observation values."""
    model=adapt(doc)
    m=field.get("measurement")
    if m not in SPECS or field.get("origin")!="MODEL_FORWARD_OUTPUT" or field.get("forward_model_status")!="EXPLICIT_UNVALIDATED":
        raise ValueError("explicit separate modeled quantity required")
    if field.get("state_input_sha256")!=sha(canonical(doc)) or not is_sha(field.get("forward_algorithm_sha256")):
        raise ValueError("forward/state provenance mismatch")
    for k in ("issued_utc","frozen_utc","valid_start_utc","valid_end_utc"):
        if field.get(k)!=model[k]:
            raise ValueError("forward chronology mismatch")
    cells,sh=support(doc["support"])
    if field.get("working_resolution_m")!=doc["support"]["working_resolution_m"]:
        raise ValueError("forward support resolution mismatch")
    v=values(field,cells,m,sh)
    for row in model["cells"]:
        if row["full_support_swe_kg_m2"] is None and v[row["cell_id"]] is not None:
            raise ValueError("forward value on incomplete model state")
    # Output passes SOO contract, not certification of actual algorithm or truth.
    return {**copy.deepcopy(field),"ledger_eligible":False,"operational":False,
            "physical_validation":False,"adapter_status":"EXTERNAL_FORWARD_UNVALIDATED"}


def fixture():
    sp={"schema":"geo-obs-common-support/0.1","geometry_sha256":"a"*64,"grid_id":"synthetic-grid",
        "crs":"EPSG:32631","working_resolution_m":20,
        "cells":[{"cell_id":"a","area_m2":400,"eligible":True},{"cell_id":"b","area_m2":400,"eligible":True}]}
    rows=[{"cell_id":"a","subcell_id":"x","area_m2":200,"engine":KINDS[0],"status":"SNOW",
           "state":{"ice":100.,"liquid":0.,"cold_j_m2":420000.}},
          {"cell_id":"a","subcell_id":"y","area_m2":200,"engine":KINDS[1],"status":"SNOW",
           "state":{"layers":[{"mass_kg_m2":50.,"depth_m":.2,"conductivity_w_m_k":.2,"enthalpy_j_m2":2*LF}]}},
          {"cell_id":"b","subcell_id":"x","area_m2":200,"engine":KINDS[0],"status":"BARE","state":None},
          {"cell_id":"b","subcell_id":"y","area_m2":200,"engine":KINDS[1],"status":"MISSING","state":None}]
    part=[{k:x[k] for k in ("cell_id","subcell_id","area_m2")} for x in rows]
    return {"schema":"geo-obs-distributed-snow-state/0.1","operational":False,"ledger_eligible":False,
            "is_synthetic":True,"support":sp,"support_sha256":sha(canonical(sp)),
            "source_sha256":"b"*64,"partition_sha256":sha(canonical(part)),"native_resolution_m":10,
            "issued_utc":"2026-12-14T12:00:00Z","frozen_utc":"2026-12-14T18:00:00Z",
            "valid_start_utc":"2026-12-15T10:00:00Z","valid_end_utc":"2026-12-15T10:00:00Z",
            "subcells":rows}


def self_test():
    f=fixture();before=sha(canonical(f));r=adapt(f)
    assert r["known_mass_kg"]==30000 and r["known_enthalpy_j"]==49600000
    assert r["cells"][0]["full_support_swe_kg_m2"]==75 and r["cells"][0]["full_support_liquid_kg_m2"]==1
    assert r["cells"][1]["known_coverage_pct"]==50 and r["cells"][1]["full_support_swe_kg_m2"] is None
    assert before==sha(canonical(f)) and r["observation_forward_field"] is None
    field={"measurement":"ALBEDO_BROADBAND","units":"1","quantity_support":"broadband_surface_albedo",
           "origin":"MODEL_FORWARD_OUTPUT","forward_model_status":"EXPLICIT_UNVALIDATED",
           "forward_algorithm_sha256":"c"*64,"state_input_sha256":before,"support_sha256":f["support_sha256"],
           "source_sha256":"d"*64,"source_id":"synthetic separate forward","forward_or_retrieval_method":"fixture",
           "native_resolution_m":10,"working_resolution_m":20,
           "cells":[{"cell_id":"a","value":.8,"usable":True},{"cell_id":"b","value":None,"usable":False}],
           **{k:f[k] for k in ("issued_utc","frozen_utc","valid_start_utc","valid_end_utc")}}
    assert external_forward(f,field)["physical_validation"] is False
    field["cells"][1].update(value=.7,usable=True)
    for bad in (lambda:external_forward(f,field),lambda:adapt(dict(f,partition_sha256="e"*64)),
                lambda:adapt(dict(f,native_resolution_m=40))):
        try:
            bad()
        except ValueError:
            pass
        else:
            raise AssertionError("invalid state/forward admitted")
    print("H10/H11 conservative spatial adapters: phase, mass, enthalpy, support, missing and forward gates PASS")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--state",type=Path)
    p.add_argument("--state-sha256")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not all((a.state,a.state_sha256,a.out)):
        p.error("externally pinned private distributed state and new output required")
    if a.state.stat().st_size>32*1024*1024:
        raise ValueError("state byte cap")
    raw=a.state.read_bytes()
    if sha(raw)!=a.state_sha256:
        raise ValueError("state byte digest mismatch")
    r=adapt(json.loads(raw));r["input_sha256"]=a.state_sha256;r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
