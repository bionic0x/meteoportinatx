"""One-way phase-volume sensitivity on a verified wet replay; not compaction."""
import argparse
import json
import math
from pathlib import Path
import tempfile
import zipfile

from geo05_snow_density_volume import ICE_DENSITY
from alp_radiation_preserve import ARTIFACTS, restore_zip
from archive_store import GDriveStore
from alp_h10_ifs72_precipitation_snow import acceptance

ARTIFACT=17319698668
PIN=(50513826949,27635,"ca0cf6e5b20068d88d850829a525354b6f760e4c8d09517c7b225d80241faca6")
WATER_DENSITY=1000.
FRAMEWORK_DENSITIES=(150.,250.,350.,450.,550.)


def finite(*values):
    return all(type(v) in (float,int) and math.isfinite(v) for v in values)


def geometry(swe,ice,liquid,framework_density):
    """Mass per horizontal square metre; material and bulk volumes in m3/m2 = m.

    framework_density is ice mass per nominal framework volume, not total
    wet bulk density. Pore fill and additive liquid volume are algebraic
    alternatives, not an empirical range or a temporal geometry law.
    """
    if not finite(swe,ice,liquid,framework_density) or not (
            swe>0 and ice>0 and liquid>=0 and 0<framework_density<=ICE_DENSITY):
        raise ValueError("outside supported phase-volume domain")
    if abs(swe-ice-liquid)>1e-8:
        raise ValueError("phase mass does not close")
    solid=ice/ICE_DENSITY
    water=liquid/WATER_DENSITY
    minimum=solid+water
    framework=ice/framework_density
    pores=max(0.,framework-solid)
    def state(depth):
        air=depth-minimum
        if air < -1e-12 or not math.isfinite(depth) or depth<=0:
            raise ArithmeticError("nonphysical conditional volume")
        return {"depth_m":depth,"bulk_density_kg_m3":swe/depth,
                "air_volume_m":max(0.,air)}
    pore_fill=(dict(status="CONDITIONAL",**state(framework))
               if water<=pores+1e-12 else
               {"status":"UNKNOWN_PORE_CAPACITY_EXCEEDED","depth_m":None,
                "bulk_density_kg_m3":None,"air_volume_m":None})
    return {"ice_framework_density_kg_m3":framework_density,
            "solid_material_m":solid,"liquid_material_m":water,
            "minimum_material_depth_m":minimum,"nominal_framework_depth_m":framework,
            "nominal_pore_volume_m":pores,
            "nominal_pore_saturation":water/pores if pores>0 else None,
            "pore_fill":pore_fill,
            "additive_liquid_volume":dict(status="CONDITIONAL",**state(framework+water)),
            "actual_depth_m":None,"actual_density_kg_m3":None}


def build(raw):
    if (raw.get("schema")!="alp-h10-ifs72-precipitation-snow-replay/1"
            or raw.get("operational") is not False or raw.get("calibrated") is not False
            or raw.get("cycle_utc")!="2026-12-18T06:00:00Z"
            or raw.get("native_cell")!=[42.5,2.]
            or tuple(raw.get(k) for k in ("fresh_atmosphere_fields","fresh_radiation_fields",
                                         "fresh_precipitation_fields"))!=(125,48,50)
            or len(raw.get("restored_archives",[]))!=5
            or any(r.get("readback_verified") is not True for r in raw["restored_archives"])):
        raise ValueError("unexpected frozen replay support")
    runs=raw["runs"]
    controls=raw["zero_precipitation_controls"]
    gate=acceptance(runs,controls,raw["trajectories"])
    if gate["status"]!="PASS" or gate!=raw["execution_acceptance"]:
        raise ValueError("source execution acceptance differs")
    rows=[]
    wet=0
    unsupported=0
    for run in runs+controls:
        snaps=run["snapshots"]
        if len(snaps)!=24 or any(s["elapsed_seconds"]!=(i+1)*10800 for i,s in enumerate(snaps)):
            raise ValueError("unexpected snapshot support")
        for s in snaps:
            if not finite(s["bulk_temp_c"]) or not -50<=s["bulk_temp_c"]<=0:
                raise ValueError("invalid bulk temperature")
            if s["liquid"]>1e-8 and s["bulk_temp_c"]!=0:
                raise ValueError("liquid outside phase equilibrium")
            wet+=int(s["liquid"]>0)
            for rho in FRAMEWORK_DENSITIES:
                g=geometry(s["swe"],s["ice"],s["liquid"],rho)
                unsupported+=int(g["pore_fill"]["status"]!="CONDITIONAL")
                rows.append({"trajectory":run.get("trajectory","ZERO_PRECIPITATION_CONTROL"),
                             "mode":run["mode"],"dt_seconds":run["dt_seconds"],
                             **s,**g})
    if len(rows)!=912*len(FRAMEWORK_DENSITIES):
        raise ArithmeticError("phase geometry matrix incomplete")
    return {"schema":"alp-h10-p6-phase-volume/1","operational":False,"calibrated":False,
            "cycle_utc":raw["cycle_utc"],"native_cell":raw["native_cell"],
            "source_archive_sha256":PIN[2],"snapshot_count":912,"wet_snapshot_count":wet,
            "density_cases":list(FRAMEWORK_DENSITIES),"geometry_rows":len(rows),
            "unsupported_pore_fill_cases":unsupported,"rows":rows,
            "actual_depth_m":None,"actual_density_kg_m3":None,
            "limitations":["Phase material volumes use prescribed ice 917 and water 1000 kg/m3.",
                           "Five framework densities are independent hypotheses, not estimated snow density.",
                           "Pore filling holds framework volume fixed and rejects excess liquid.",
                           "Additive liquid volume is an algebraic alternative, not a physical upper bound.",
                           "No temporal compaction, metamorphism, stratigraphy, observed depth or feedback.",
                           "Snapshots are three-hour endpoints, not within-step extremes."]}


def run(store,out):
    if ARTIFACTS.get(ARTIFACT)!=PIN:
        raise ValueError("strict replay pin differs")
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"strict.zip"
        restore=restore_zip(store,ARTIFACT,path)
        if restore.get("readback_verified") is not True:
            raise ValueError("unverified restore")
        with zipfile.ZipFile(path) as z:
            if z.namelist()!=["precipitation-snow-replay.json"] or z.testzip() is not None:
                raise ValueError("unexpected ZIP members")
            result=build(json.loads(z.read("precipitation-snow-replay.json")))
        result["restored_receipt"]=restore
    out.mkdir(parents=True,exist_ok=True)
    (out/"phase-volume.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:result[k] for k in ("snapshot_count","wet_snapshot_count",
                                          "geometry_rows","unsupported_pore_fill_cases")}))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    run(GDriveStore(),p.parse_args().out)
