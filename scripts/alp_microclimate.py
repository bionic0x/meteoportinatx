#!/usr/bin/env python3
"""H4: pressure-level interpolation on archived NWP profiles, experimental only."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from weather_core import wet_bulb_psychro  # noqa: E402

STATIONS={"masella":"masella","la-molina":"la_molina"}
LEVELS=(1000,925,850,800,750,700,650,600,500)
STEP=50
MAX_GAP=1500
MAX_CYCLE_AGE=timedelta(hours=36)


def finite(v):
    return type(v) in (float,int) and math.isfinite(v)


def utc(value):
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.tzinfo is None:
        dt=dt.replace(tzinfo=timezone.utc)  # NWP capture contract: timezone UTC
    return dt.astimezone(timezone.utc)


def dew(t,rh):
    if not finite(t) or not -100<t<60 or not finite(rh) or not 0<rh<=100:
        return None
    g=math.log(rh/100)+17.62*t/(243.12+t)
    return 243.12*g/(17.62-g)


def field(row,model,key,i,n,unit):
    h=row["hourly"]
    name=key+"_"+model if key+"_"+model in h else key
    values=h.get(name)
    if not isinstance(values,list) or len(values)!=n:
        return None
    if row.get("hourly_units",{}).get(name) not in unit:
        return None
    v=values[i]
    return v if finite(v) else None


def column(row,model,i):
    z=row.get("elevation")
    if not finite(z):
        return []
    n=len(row["hourly"]["time"])
    def get(k,units):
        return field(row,model,k,i,n,units)
    t=get("temperature_2m",("°C","C"))
    td=get("dew_point_2m",("°C","C"))
    if td is None:
        td=dew(t,get("relative_humidity_2m",("%",)))
    ps=get("surface_pressure",("hPa",))
    points=[]
    if all(finite(v) for v in (t,td,ps)) and -100<t<60 and -110<td<=t+0.1 and 200<ps<=1100:
        points.append((z+2,t,min(t,td),ps,"surface"))
    for p in LEVELS:
        h=get(f"geopotential_height_{p}hPa",("m","gpm"))
        a=get(f"temperature_{p}hPa",("°C","C"))
        d=dew(a,get(f"relative_humidity_{p}hPa",("%",)))
        # Require above surface irrespective of whether the surface T/Td exists.
        if h is not None and h>z+2 and d is not None and (ps is None or p<ps):
            points.append((h,a,d,p,str(p)))
    points.sort()
    if any(b[0]<=a[0] or b[3]>=a[3] for a,b in zip(points,points[1:])):
        return []
    return points


def interpolate(points,z, *, max_gap=MAX_GAP):
    if not finite(max_gap) or max_gap <= 0:
        raise ValueError("invalid maximum vertical gap")
    if not finite(z) or not points:
        return None
    for h,t,td,p,level in points:
        if z==h:
            return {"t_c":t,"td_c":td,"p_hpa":p,"tw_c":wet_bulb_psychro(t,td,p),
                    "lapse_c_km":None,"bracket":[level,level]}
    for a,b in zip(points,points[1:]):
        if not a[0]<z<b[0] or b[0]-a[0]>max_gap:
            continue
        w=(z-a[0])/(b[0]-a[0])
        t=a[1]+w*(b[1]-a[1])
        td=min(t,a[2]+w*(b[2]-a[2]))
        p=math.exp(math.log(a[3])+w*(math.log(b[3])-math.log(a[3])))
        return {"t_c":t,"td_c":td,"p_hpa":p,"tw_c":wet_bulb_psychro(t,td,p),
                "lapse_c_km":(b[1]-a[1])/(b[0]-a[0])*1000,"bracket":[a[4],b[4]]}
    return None



def field_state(row, model, key, i, valid_units):
    """Summarize provider-field admissibility; do not reinterpret units or fill gaps."""
    hourly=row.get("hourly") or {}
    name=key+"_"+model if key+"_"+model in hourly else key
    if name not in hourly:
        return "VARIABLE_ABSENT"
    values=hourly[name]
    if not isinstance(values,list) or len(values)!=len(hourly.get("time") or []):
        return "INVALID_LENGTH"
    if i>=len(values) or not finite(values[i]):
        return "MISSING_OR_NONFINITE"
    if (row.get("hourly_units") or {}).get(name) not in valid_units:
        return "UNIT_MISMATCH"
    return "OK"


def pressure_gap_reason(row, model, i, points):
    """Classify an observed 850–700 hPa gap without changing interpolation.

    The archived provider record is not a native GRIB receipt. A gap compatible
    with the IFS open catalogue is evidence of compatibility, not proof of
    upstream provenance or a target-specific coverage failure.
    """
    for a, b in zip(points, points[1:]):
        if (a[4], b[4]) != ("850", "700") or b[0] - a[0] <= MAX_GAP:
            continue
        states = [
            field_state(row, model, f"{key}_{p}hPa", i, units)
            for p in (800, 750)
            for key, units in (
                ("geopotential_height", ("m", "gpm")),
                ("temperature", ("°C", "C")),
                ("relative_humidity", ("%",)),
            )
        ]
        if any(s in ("UNIT_MISMATCH", "INVALID_LENGTH") for s in states):
            return "INTERMEDIATE_FIELD_QC_REJECTED"
        if all(s in ("VARIABLE_ABSENT", "MISSING_OR_NONFINITE") for s in states):
            if model == "ecmwf_ifs025":
                return "STRUCTURAL_LEVEL_GAP_COMPATIBLE"
            return "UNRESOLVED_LEVEL_GAP"
        return "INTERMEDIATE_LEVEL_UNUSABLE"
    return None


def vertical_evidence(row, model, idx):
    """Aggregated, source-grounded vertical QC; never claims a missing model is valid.

    Keeps counts and field names, never raw samples or calibration claims.
    The code reports potential causes rather than silently relaxing MAX_GAP.
    """
    fields=[("temperature_2m",("°C","C")),
            ("dew_point_2m",("°C","C")),
            ("relative_humidity_2m",("%",)),
            ("surface_pressure",("hPa",))]
    for pressure in LEVELS:
        fields.extend(((f"geopotential_height_{pressure}hPa",("m","gpm")),
                       (f"temperature_{pressure}hPa",("°C","C")),
                       (f"relative_humidity_{pressure}hPa",("%",))))
    invalid=defaultdict(Counter)
    columns=Counter()
    pressure_gaps=Counter()
    for i in idx:
        for key,units in fields:
            status=field_state(row,model,key,i,units)
            if status!="OK":
                invalid[key][status]+=1
        pts=column(row,model,i)
        reason=pressure_gap_reason(row,model,i,pts)
        if reason is not None:
            pressure_gaps[reason]+=1
        if not pts:
            columns["NO_USABLE_COLUMN"]+=1
        elif len(pts)==1:
            columns["ONE_LEVEL_ONLY"]+=1
        else:
            columns["TWO_OR_MORE_LEVELS"]+=1
    return {"inspected_hours":len(idx),
            "model_surface_height_m":row.get("elevation"),
            "columns":dict(sorted(columns.items())),
            "pressure_gap_reasons":dict(sorted(pressure_gaps.items())),
            "pressure_gap_basis":"adjacent usable 850/700 hPa archived column; not target-specific or native provenance",
            "coverage_contract":"ARCHIVED_SFC_PL_STRICT_1500",
            "field_rejections":{key:dict(sorted(c.items())) for key,c in sorted(invalid.items())},
            "qc_basis":"raw archived hourly fields; no model extrapolation"}


def coverage_status(known, expected):
    """Availability is a statement about known hourly piste bands, not model count."""
    if not expected:
        return "UNKNOWN_NO_TERRAIN_COVERAGE"
    if known==0:
        return "NO_VERTICAL_COVERAGE"
    if 0<known<expected:
        return "PARTIAL_VERTICAL_COVERAGE"
    if known==expected:
        return "VALID"
    raise ValueError("invalid vertical coverage counts")


def windows(times,good,minimum=4):
    result=[]
    start=None
    for i,yes in enumerate([*good,False]):
        if yes and start is None:
            start=i
        elif not yes and start is not None:
            if i-start>=minimum:
                result.append({"start_utc":times[start],"hours":i-start})
            start=None
    return result


def grid_for_pistes(terrain,topo):
    if terrain.get("schema")!="alp-terrain/1" or topo.get("schema")!="alp-topology-candidates/1":
        raise ValueError("invalid terrain or topology")
    names={w["osm_id"]:w for w in topo["ways"]}
    if len(names)!=len(topo["ways"]):
        raise ValueError("duplicate topology ID")
    out={d:[] for d in STATIONS}
    seen=set()
    for r in terrain["profiles"]:
        if r["kind"]!="piste":
            continue
        oid=r["osm_id"]
        if oid in seen:
            raise ValueError("duplicate piste")
        seen.add(oid)
        w=names[oid]
        if len(w["domains"])!=1 or w["domains"][0] not in out:
            raise ValueError("ambiguous domain")
        a,b=r["min_sampled_m"],r["max_sampled_m"]
        bands=[] if r["elevation_coverage"]!=1 or not finite(a) or not finite(b) else list(range(math.floor(a/STEP)*STEP,math.ceil(b/STEP)*STEP+STEP,STEP))
        out[w["domains"][0]].append({"osm_id":oid,"name":w["name"],"altitude_bands_m":bands})
    if seen!=set(names):
        raise ValueError("incomplete terrain join")
    return out


def rejection_reason(points,z):
    """Explain a failed interpolation without relaxing the physical limits."""
    if not points:
        return "NO_USABLE_COLUMN"
    if z<points[0][0]:
        return "BELOW_LOWEST_LEVEL"
    if z>points[-1][0]:
        return "ABOVE_HIGHEST_LEVEL"
    for a,b in zip(points,points[1:]):
        if a[0]<z<b[0] and b[0]-a[0]>MAX_GAP:
            return "GAP_EXCEEDS_LIMIT"
    return "UNKNOWN"


def exclusion(meta):
    """Why a profile record cannot be used, or None. An old cycle is STALE, a missing time is UNKNOWN."""
    if meta["inicializacion_estado"]!="OK" or not meta.get("inicializacion_utc"):
        return {"status":"UNKNOWN","reason":"CYCLE_NOT_CONFIRMED"}
    # Archive creation can precede receipt of a particular profile by minutes.
    if not meta.get("descarga_utc"):
        return {"status":"UNKNOWN","reason":"RECEIPT_TIME_MISSING"}
    issue,capture,received=(utc(meta[k]) for k in ("inicializacion_utc","captura_utc","descarga_utc"))
    if received<capture or capture<issue:
        return {"status":"UNKNOWN","reason":"INCONSISTENT_TIMES"}
    if received-issue>MAX_CYCLE_AGE:
        return {"status":"STALE","reason":"CYCLE_OLDER_THAN_36H"}
    return None


def excluded(model,cycle,why):
    """One explicit state per resort: an unusable model is never silently dropped nor counted as valid."""
    return {"model":model,"cycle":cycle,"stations":{d:dict(why) for d in STATIONS}}


def aged(model,cycle,capture,asof):
    """A model accepted earlier and dropped now: STALE only if it is truly old, otherwise its times are UNKNOWN."""
    old=asof-utc(cycle)>MAX_CYCLE_AGE or asof-utc(capture)>timedelta(hours=12)
    return excluded(model,cycle,{"status":"STALE","reason":"TOO_OLD_WHEN_USED"} if old
                    else {"status":"UNKNOWN","reason":"INCONSISTENT_TIMES"})


def select_models(records,grid):
    """Newest confirmed cycle per model. Whatever cannot be used is returned with its reason."""
    selected,unconfirmed={},{}
    for rec,h in records:
        m,meta=rec["modelo"],rec["tiempos"]
        if meta["inicializacion_estado"]!="OK" or not meta.get("inicializacion_utc"):
            unconfirmed[m]=excluded(m,meta.get("inicializacion_utc"),exclusion(meta))
        elif m not in selected or utc(meta["inicializacion_utc"])>utc(selected[m][0]["tiempos"]["inicializacion_utc"]):
            selected[m]=(rec,h)
    models=[]
    rejected=[v for m,v in sorted(unconfirmed.items()) if m not in selected]
    for m,(rec,h) in selected.items():
        value=evaluate_record(rec,grid)
        if value is not None:
            models.append({**value,"record_sha256":h})
        else:
            rejected.append(excluded(m,rec["tiempos"]["inicializacion_utc"],exclusion(rec["tiempos"])))
    return models,rejected


def evaluate_record(rec,grid):
    if rec.get("pista")!="perfiles" or rec.get("tipo")!="perfil":
        raise ValueError("profile record required")
    meta=rec["tiempos"]
    if exclusion(meta) is not None:
        return None
    capture,received=utc(meta["captura_utc"]),utc(meta["descarga_utc"])
    rows=rec["original"]["json"]
    rows=rows if isinstance(rows,list) else [rows]
    points=rec["puntos"]
    if len(rows)!=len(points) or len({p["id"] for p in points})!=len(points):
        raise ValueError("profile location mismatch")
    result={"model":rec["modelo"],"cycle":meta["inicializacion_utc"],"captured_at":meta["captura_utc"],"received_at":received.isoformat(),"stations":{}}
    for domain,station in STATIONS.items():
        matches=[(r,p) for r,p in zip(rows,points) if p["id"]==station]
        if len(matches)!=1:
            continue
        row,p=matches[0]
        if row.get("elevation")!=p.get("cota_proveedor_m") or row.get("utc_offset_seconds")!=0:
            raise ValueError("profile height or timezone mismatch")
        times=[utc(v) for v in row["hourly"]["time"]]
        if not times or any(b-a!=timedelta(hours=1) for a,b in zip(times,times[1:])):
            raise ValueError("non-contiguous hourly axis")
        # No hours already underway at capture, no interpolation in time.
        idx=[i for i,t in enumerate(times) if received<t<=capture+timedelta(days=10)]
        axis=[times[i].isoformat() for i in idx]
        bands=sorted({z for w in grid[domain] for z in w["altitude_bands_m"]})
        series={str(z):[] for z in bands}
        rejects=defaultdict(Counter)
        for i in idx:
            pts=column(row,rec["modelo"],i)
            for z in bands:
                v=interpolate(pts,z)
                if v is None:
                    rejects[str(z)][rejection_reason(pts,z)]+=1
                else:
                    v={k:round(x,3) if isinstance(x,float) else x for k,x in v.items()}
                series[str(z)].append(v)
        pistes=[]
        for w in grid[domain]:
            b=w["altitude_bands_m"]
            values=[[series[str(z)][j] for z in b] for j in range(len(idx))]
            complete=[bool(v) and all(x is not None for x in v) for v in values]
            worst=[max(x["tw_c"] for x in v) if ok else None for v,ok in zip(values,complete)]
            pistes.append({**w,"known_hours":sum(complete),"expected_hours":len(idx),
                           "worst_sampled_band_tw_c":worst,
                           "windows_le_minus2":windows(axis,[v is not None and v<=-2 for v in worst]),
                           "windows_le_minus4":windows(axis,[v is not None and v<=-4 for v in worst])})
        known=sum(w["known_hours"] for w in pistes)
        expected=sum(w["expected_hours"] for w in pistes)
        evidence=vertical_evidence(row,rec["modelo"],idx)
        evidence["rejections_by_band_m"]={k:dict(v) for k,v in rejects.items()}
        evidence["hours_excluded_before_receipt"]=sum(capture<t<=received for t in times)
        result["stations"][domain]={"model_surface_m":row["elevation"],"times_utc":axis,
                                     "bands":series,"pistes":pistes,
                                     "quality":{"status":coverage_status(known,expected),
                                                "known_piste_hours":known,
                                                "expected_piste_hours":expected,
                                                "input_evidence":evidence}}
    return result


def read_records(root):
    # Reuse capture-index integrity rather than trusting filenames.
    indexed={}
    for path in sorted((root/"indice").glob("*.json")):
        for rel,h in json.loads(path.read_bytes())["ficheros"].items():
            if not rel.startswith("perfiles/"):
                continue
            target=(root/rel).resolve()
            if root.resolve() not in target.parents:
                raise ValueError("unsafe index path")
            if rel in indexed and indexed[rel]!=h:
                raise ValueError("conflicting profile digest")
            indexed[rel]=h
    records=[]
    for rel,h in indexed.items():
        raw=(root/rel).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=h:
            raise ValueError("profile hash mismatch")
        rec=json.loads(gzip.decompress(raw))
        if rec["pista"]!="perfiles" or rel.split("/")[1]!=rec["modelo"]:
            raise ValueError("profile identity mismatch")
        records.append((rec,h))
    return records


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("terrain","topology","archive","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    terrain,topo=a.terrain.read_bytes(),a.topology.read_bytes()
    t=json.loads(terrain)
    if t["source"]["topology_sha256"]!=hashlib.sha256(topo).hexdigest():
        raise ValueError("terrain lineage mismatch")
    grid=grid_for_pistes(t,json.loads(topo))
    models,rejected=select_models(read_records(a.archive),grid)
    result={"schema":"alp-microclimate/1","scope":"archived_profile_vertical_interpolation",
            "source_sha256":{"terrain":hashlib.sha256(terrain).hexdigest(),"topology":hashlib.sha256(topo).hexdigest()},
            "altitude_step_m":STEP,"max_vertical_gap_m":MAX_GAP,"models":models,
            "excluded_models":rejected,
            "cold_pool_correction":None,"snowline_m":None,"calibrated":False,"actual_production":None,
            "warning":"Altitude bands at one coarse model point per resort, not local observations or current forecast."}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,allow_nan=False,separators=(",",":"))+"\n",encoding="utf-8")
    print(json.dumps({"models":len(models),"excluded_models":rejected,"summary":[{"model":m["model"],"cycle":m["cycle"],
        "stations":{d:{"hours":len(s["times_utc"]),"pistes":len(s["pistes"]),
            "known_piste_hours":sum(w["known_hours"] for w in s["pistes"]),
            "expected_piste_hours":sum(w["expected_hours"] for w in s["pistes"]),
            "status":s["quality"]["status"],
            "vertical_input_evidence":s["quality"]["input_evidence"]}
            for d,s in m["stations"].items()}} for m in models]}))
    return 0 if models else 1


if __name__=="__main__":
    raise SystemExit(main())
