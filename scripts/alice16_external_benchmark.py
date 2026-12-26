"""External hydraulic benchmarks on fixed synthetic geometry; no field admission."""
import argparse
import importlib.metadata
import json
from pathlib import Path

def anuga_run(out):
    import numpy as np
    import anuga
    rows = []
    for dx in (1., .5):
        points, vertices, boundary = anuga.rectangular_cross(int(40/dx), int(4/dx), len1=40., len2=4.)
        d = anuga.Domain(points, vertices, boundary)
        d.set_store(False)
        d.set_quantity("elevation", 0.)
        d.set_quantity("friction", 0.)
        d.set_quantity("stage", np.where(d.centroid_coordinates[:,0] < 20.,1.,.2), location="centroids")
        d.set_quantity("xmomentum",0.)
        d.set_quantity("ymomentum",0.)
        wall = anuga.Reflective_boundary(d)
        d.set_boundary({tag:wall for tag in boundary.values()})
        area = d.areas
        stage = d.quantities["stage"].centroid_values
        mass0 = float(np.dot(area,stage))
        if abs(mass0-96.)>1e-8:
            raise ValueError("fixed initial volume mismatch")
        for _ in d.evolve(yieldstep=.25,finaltime=1.):
            pass
        h = d.quantities["stage"].centroid_values.copy()
        q = d.quantities["xmomentum"].centroid_values.copy()
        mass = float(np.dot(area,h))
        if not np.all(np.isfinite(h)) or not np.all(np.isfinite(q)):
            raise ValueError("nonfinite solution")
        # Flat closed channel, same geometry at both resolutions, before wall reflection.
        rows.append({"dx_m":dx,"time_s":1.,"mass_initial_m3":mass0,
                     "mass_final_m3":mass,"mass_residual_m3":mass-mass0,
                     "min_depth_m":float(h.min()),"max_depth_m":float(h.max()),
                     "max_abs_q_m2s":float(np.max(np.abs(q))),
                     "centroids":d.centroid_coordinates.tolist(),
                     "areas_m2":area.tolist(),"depth_m":h.tolist(),"qx_m2s":q.tolist()})
    return {"package":importlib.metadata.version("anuga"),"case":"closed wet dam-break",
            "rows":rows,"pass":all(abs(r["mass_residual_m3"])<1e-4 and r["min_depth_m"]>=-1e-9 and r["max_abs_q_m2s"]>0 for r in rows)}


def swmm_run(out):
    from swmm.toolkit import solver
    # Fixed 20 m2 storage, initial depth 1m, draining through a 0.1m outlet.
    # EPA SWMM dynamic-wave, free outfall, no inflow, loss or rainfall.
    inp = out/"storage.inp"
    rpt = out/"storage.rpt"
    binary = out/"storage.out"
    inp.write_text("""[TITLE]
ALICE16 synthetic storage drain

[OPTIONS]
FLOW_UNITS CMS
FLOW_ROUTING DYNWAVE
START_DATE 01/01/2025
START_TIME 00:00:00
REPORT_START_DATE 01/01/2025
REPORT_START_TIME 00:00:00
END_DATE 01/01/2025
END_TIME 00:02:00
REPORT_STEP 00:00:05
WET_STEP 00:00:05
DRY_STEP 00:00:05
ROUTING_STEP 00:00:01
ALLOW_PONDING NO

[STORAGE]
;;Name Elev MaxDepth InitDepth Shape A B C PondedArea EvapFrac
S 0 3 1 FUNCTIONAL 0 0 20 0 0

[OUTFALLS]
O 0 FREE NO

[ORIFICES]
R S O SIDE 0 0.65 NO 0

[XSECTIONS]
R CIRCULAR 0.1 0 0 0 1

[REPORT]
INPUT NO
CONTINUITY YES
FLOWSTATS YES
NODES ALL
LINKS ALL

[COORDINATES]
S 0 0
O 10 0
""")
    solver.swmm_run(str(inp),str(rpt),str(binary))
    if not rpt.is_file() or not binary.is_file() or binary.stat().st_size==0:
        raise ValueError("missing SWMM output")
    import re
    content=rpt.read_text(errors="replace")
    matches=re.findall(r"Continuity Error \(%\)\s+\.*\s*([-+]?\d+\.\d+)",content)
    errors=[float(x) for x in matches]
    if not errors or re.search(r"ERROR\s+\d+:",content):
        raise ValueError("SWMM report continuity unavailable")
    return {"package":importlib.metadata.version("swmm-toolkit"),"case":"storage/orifice drainage",
            "continuity_errors_pct":errors,"pass":max(map(abs,errors))<1.}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--solver",choices=["anuga","swmm"],required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    result={"solver":a.solver,"physical_validation":False,"operational":False,"ledger_eligible":False}
    try:
        result.update((anuga_run if a.solver=="anuga" else swmm_run)(a.out))
    except Exception as exc:
        result.update(error_type=type(exc).__name__,error=str(exc)[:300],**{"pass":False})
    (a.out/"benchmark.json").write_text(json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+"\n")
    print("PASS" if result["pass"] else "FAIL")
    return int(not result["pass"])


if __name__=="__main__":
    raise SystemExit(main())
