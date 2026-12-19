"""DUST-01/03: offline mineral deposition and passive tracer contract.

No retrieval, aerosol-to-deposition conversion, snowpack water changes or optical
calibration. All mass is mineral dust in mg per horizontal square metre.
"""
import math
import re
from datetime import datetime, timedelta

PROVIDERS = {"MONARCH": ("mg/m2", "preceding_3h_accumulation"),
             "CAMS": ("kg/m2/s", "interval_mean_flux")}
SINKS = ("ground", "runoff", "wind")
SHA = re.compile(r"[0-9a-f]{64}")


def finite(v):
    return type(v) in (float, int) and math.isfinite(v)


def mass(v):
    if not finite(v) or v < 0:
        raise ValueError("nonfinite or negative mineral mass")
    return float(v)


def utc(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.utcoffset() != timedelta(0):
        raise ValueError("explicit UTC required")
    return t


def identity(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing source identity")
    return value


def digest(value):
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise ValueError("missing original SHA-256")
    return value


def normalize(*, provider, unit, temporal_kind, start_utc, end_utc, cycle_utc,
              source_cell, support_id, source_sha256, dry, wet):
    """Normalize documented interval totals; never integrate instantaneous flux.

    CAMS input must already have been decoded into interval-mean flux with all
    required size bins/processes accounted for, without double counting. This
    contract does not verify that upstream decoder or archive. Missing stays null.
    support_id is an explicit co-registration identifier, not native grid identity.
    """
    if provider not in PROVIDERS or (unit, temporal_kind) != PROVIDERS[provider]:
        raise ValueError("unsupported provider/unit/time representation")
    a,b,c = map(utc, (start_utc,end_utc,cycle_utc))
    seconds = (b-a).total_seconds()
    if not 0 < seconds <= 86400 or c > a:
        raise ValueError("invalid forecast interval")
    if provider == "MONARCH" and seconds != 10800:
        raise ValueError("MONARCH requires preceding three hours")
    scale = 1. if provider == "MONARCH" else 1e6*seconds
    amounts = [None if v is None else mass(mass(v)*scale) for v in (dry,wet)]
    return {"schema":"dust-deposition-interval/1", "operational":False,
            "provider":provider,"original_unit":unit,"temporal_kind":temporal_kind,
            "cycle_utc":c.isoformat(),"start_utc":a.isoformat(),"end_utc":b.isoformat(),
            "source_cell":identity(source_cell),"support_id":identity(support_id),
            "source_sha256":digest(source_sha256),"source_readback_verified":False,
            "dry_mg_m2":amounts[0],"wet_mg_m2":amounts[1],
            "status":"COMPLETE_CONDITIONAL" if None not in amounts else "UNKNOWN",
            "observed":False}


def diagnose(deposition, precipitation):
    """Conditional co-occurrence, not a phase-specific scavenging estimate."""
    if deposition.get("schema")!="dust-deposition-interval/1":
        raise ValueError("unexpected deposition contract")
    for key in ("start_utc","end_utc"):
        if utc(deposition[key])!=utc(precipitation[key]):
            raise ValueError("precipitation temporal support differs")
    if deposition["support_id"]!=precipitation["support_id"]:
        raise ValueError("precipitation spatial support differs")
    digest(precipitation["source_sha256"])
    wet=deposition["wet_mg_m2"]
    rain,snow=precipitation["rain_mm"],precipitation["snow_swe_mm"]
    for v in (wet,rain,snow):
        if v is not None:
            mass(v)
    if wet is None:
        status="UNKNOWN_DEPOSITION"
    elif wet==0:
        status="NO_MODELED_WET_DUST"
    elif rain is None or snow is None:
        status="UNKNOWN_PRECIPITATION_PHASE"
    elif rain>0 and snow>0:
        status="CONDITIONAL_MIXED_PRECIPITATION_DUST"
    elif rain>0:
        status="CONDITIONAL_RAIN_DUST"
    elif snow>0:
        status="CONDITIONAL_SNOW_DUST"
    else:
        status="UNRESOLVED_WET_DUST_WITHOUT_MATCHED_PRECIPITATION"
    return {"status":status,"wet_mg_m2":wet,"rain_mm":rain,"snow_swe_mm":snow,
            "observed_mud":None,"rain_dust_mg_m2":None,"snow_dust_mg_m2":None,
            "precipitation_sha256":precipitation["source_sha256"],
            "limitations":"Same-support co-occurrence, not observed mud or phase-specific dust partition."}


def advance(layers, deposition, *, dry_allocation, wet_allocation, transfers=()):
    """Passive tracer ledger. Independent of snow-water/enthalpy integration.

    layers maps caller-owned layer IDs to dust mass, including new empty layers.
    dry/wet allocation maps layer IDs or ground to explicit fractions summing to
    one; no default capture efficiency. Transfers are (source,target,mg/m2),
    applied simultaneously after deposition. Targets may be layers or external
    sinks. Export, burial, exposure and washout are prescribed, not inferred.
    Layer ordering, SWE, phase change and snow mass are managed by the caller.
    """
    if not isinstance(layers, dict) or set(layers)&set(SINKS):
        raise ValueError("invalid layer inventory")
    for k in layers:
        identity(k)
    state={k:mass(v) for k,v in layers.items()}
    initial=math.fsum(state.values())
    if deposition.get("schema")!="dust-deposition-interval/1" or deposition.get("status")!="COMPLETE_CONDITIONAL":
        raise ValueError("complete conditional deposition required")
    dry,wet=map(mass,(deposition["dry_mg_m2"],deposition["wet_mg_m2"]))
    sinks=dict.fromkeys(SINKS,0.)
    for amount,allocation in ((dry,dry_allocation),(wet,wet_allocation)):
        if not isinstance(allocation,dict) or not allocation or set(allocation)-set(state)-{"ground"}:
            raise ValueError("invalid explicit deposition allocation")
        fractions={k:mass(v) for k,v in allocation.items()}
        if any(v>1 for v in fractions.values()) or abs(math.fsum(fractions.values())-1)>1e-12:
            raise ValueError("deposition allocation must sum to one")
        for k,f in fractions.items():
            dest=state if k in state else sinks
            dest[k]+=amount*f
    # All outgoing transfers are limited by the pre-transfer layer mass:
    # newly received dust cannot be exported again in the same step.
    outgoing={k:[] for k in state}
    incoming={k:[] for k in (*state,*SINKS)}
    for source,target,value in transfers:
        if source not in state or target not in incoming or source==target:
            raise ValueError("invalid tracer transfer")
        v=mass(value)
        outgoing[source].append(v)
        incoming[target].append(v)
    result={}
    for k,v in state.items():
        out=math.fsum(outgoing[k])
        if out>v:
            raise ValueError("tracer export exceeds available layer mass")
        result[k]=mass(v-out+math.fsum(incoming[k]))
    sinks={k:mass(v+math.fsum(incoming[k])) for k,v in sinks.items()}
    total=math.fsum((initial,dry,wet))
    residual=math.fsum((total,-math.fsum(result.values()),-math.fsum(sinks.values())))
    if not finite(residual) or abs(residual)>max(1e-8,1e-12*total):
        raise ArithmeticError("mineral dust mass balance failed")
    return {"schema":"dust-passive-tracer/1","operational":False,"calibrated":False,
            "layers_mg_m2":result,"exports_mg_m2":sinks,"initial_mg_m2":initial,
            "dry_input_mg_m2":dry,"wet_input_mg_m2":wet,
            "mass_residual_mg_m2":residual,"actual_deposition":None,
            "albedo":None,"snow_water_mass_changed":False}


def concentration(dust_mg_m2, swe_kg_m2):
    """Mineral mass per kg of total snow water (mg/kg); not optical active mass."""
    d,s=map(mass,(dust_mg_m2,swe_kg_m2))
    if s==0:
        return None
    return mass(d/s)
