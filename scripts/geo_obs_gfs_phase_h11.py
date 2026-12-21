#!/usr/bin/env python3
"""Same-cycle GFS spectral/atmospheric conditional H11, exact split support."""
import argparse,io,json,math,subprocess,zipfile
from pathlib import Path
from geo_obs_spatial_operator import canonical,sha
from geo_obs_slope_coupling import source,basis
from geo_obs_h11_hydraulic_skin import simulate
from geo_obs_h11_mass_exchange import SWE,T0
from alp_surface_energy import CI,SIGMA

PINS={
 "sw":(17336148961,"56d6e82cab1cc60bb074b8b3ab52720a7f4c649ab118d25c3ba32009c85cd003","geo-obs-gfs-gaussian-slope.json","71c72c9698cca930bf36ab4e99699de879f7c147aff4ade6f3b5971f873fb61d"),
 "met":(17336638165,"212a99596f3c4ccb33bf72fb0c7e04a33ba6b46b11c0881e0763859b87427a99","geo-obs-ros-frozen/gfs.json","e49985dd77b46e1e11055ab24ffe94c20f72d70c8dbcfac3be8dfa4deff2f896")}
PHASES={"ALL_SNOW":1.,"MIXED_50":.5,"ALL_RAIN":0.}
GRID="d148232363f3ee97381b5e143fbcafa51d8f4a175c020e0da1a481f9d43f17da"

def pinned(key,path=None):
    aid,pin,name,receipt=PINS[key]
    raw=Path(path).read_bytes() if path else subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{aid}/zip"],capture_output=True,check=True,timeout=90).stdout
    if sha(raw)!=pin:raise ValueError("archive pin")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:raise ValueError("ZIP CRC")
        d=json.loads(z.read(name))
    h=d.pop("sha256_receipt")
    if h!=receipt or sha(canonical(d))!=h or any(d[k] is not False for k in ("physical_validation","operational","ledger_eligible")):raise ValueError("receipt pin/scope")
    return d

def phase(total,fraction):
    if not all(math.isfinite(x) for x in (total,fraction)) or total<0 or not 0<=fraction<=1:raise ValueError("phase scenario domain")
    snow=total*fraction
    return snow,total-snow

def endpoint(x):
    return tuple(x[k] for k in ("air_c","dewpoint_c","pressure_hpa","u_ms","v_ms"))

def run(sw_path=None,met_path=None,rad_path=None):
    sw=pinned("sw",sw_path);met=pinned("met",met_path);rad=source(rad_path)
    if sw["grid_sha256"]!=GRID or sw["window_start_utc"]!="2026-12-20T09:00:00+00:00" or met["phase"]!="UNKNOWN":raise ValueError("cycle/support contract")
    for x in met["rows"]:
        m=x["metadata"]
        if (m["centre"],m["dataDate"],m["dataTime"],m["gridType"],m["Ni"],m["Nj"])!=("kwbc",20261219,1800,"regular_gg",3072,1536):raise ValueError("met source metadata")
    nodes={tuple(x["ij"]):x for x in met["nodes"]};sites={x["site"]:{q["cell_id"]:q for q in x["cells"]} for x in rad["rows"]};out=[]
    for site in sw["rows"]:
        rows=[]
        for cell in site["fields"]:
            geo=sites[site["site"]][cell["cell_id"]]
            if cell["area_m2"]!=geo["area_m2"]:raise ValueError("terrain support")
            c,_=basis(cell["area_m2"],geo["slope_deg"])
            sky=geo["tilted_sky_factors"]["10000"]["linear"]
            if not 0<=sky<=1:raise ValueError("sky factor")
            if not math.isclose(math.fsum(p["area_m2"] for p in cell["pieces"]),cell["area_m2"],abs_tol=.001,rel_tol=1e-9):raise ValueError("piece closure")
            for p in cell["pieces"]:
                n=nodes[tuple(p["native_ij"])]
                if n["latlon"]!=p["native_latlon"]:raise ValueError("node mismatch")
                for name,f in PHASES.items():
                    row={"cell_id":cell["cell_id"],"native_ij":p["native_ij"],"area_m2":p["area_m2"],"scenario":name}
                    if n["status"]!="PHASE_UNKNOWN" or p["slope_sw_w_m2"] is None or any(x["dewpoint_c"]>x["air_c"] for x in n["endpoints"]):
                        rows.append({**row,"status":"FORCING_REJECTED"});continue
                    snow,rain=phase(n["precip_total_kg_m2"],f)
                    lw=sky*n["lw_mean_w_m2"]+(1-sky)*.99*SIGMA*263.15**4
                    a,b=map(endpoint,n["endpoints"])
                    sim=simulate(p["area_m2"],geo["slope_deg"],p["slope_sw_w_m2"][0],lw,a,b,snow,rain,dt=300)
                    final=sim["final_layers"]
                    mass=math.fsum(x["mass_kg_m2"] for x in final)/c if final else None
                    energy=math.fsum(x["enthalpy_j_m2"] for x in final)*sim["facet_area_m2"] if final else None
                    rows.append({**sim,**row,"snow_horizontal_kg_m2":snow,"rain_horizontal_kg_m2":rain,
                        "lw_slope_w_m2":lw,"sw_slope_w_m2":p["slope_sw_w_m2"][0],
                        "final_swe_horizontal":mass,"initial_mass_kg":SWE*p["area_m2"],"initial_energy_j":SWE*p["area_m2"]*CI*T0,"final_energy_j":energy})
        cases={}
        for scenario in PHASES:
            rr=[x for x in rows if x["scenario"]==scenario];good=[x for x in rr if x["status"]=="COMPLETE"];area=math.fsum(x["area_m2"] for x in good)
            cases[scenario]={"attempted_pieces":len(rr),"complete_pieces":len(good),"coverage_pct":100*area/site["area_m2"],
                "mean_final_swe_mm":math.fsum(x["final_swe_horizontal"]*x["area_m2"] for x in good)/area if area else None,
                "mean_precip_mm":math.fsum((x["snow_horizontal_kg_m2"]+x["rain_horizontal_kg_m2"])*x["area_m2"] for x in good)/area if area else None,
                "runoff_kg":math.fsum(x["terms_slope_m2"]["runoff"]*x["facet_area_m2"] for x in good),
                "max_abs_mass_residual_kg":max((abs(x["mass_residual_kg"]) for x in good),default=None),
                "max_abs_energy_residual_j":max((abs(x["energy_residual_j"]) for x in good),default=None),
                "status_counts":{k:sum(x["status"]==k for x in rr) for k in sorted({x["status"] for x in rr})}}
        out.append({"site":site["site"],"domain_area_m2":site["area_m2"],"scenarios":cases,"fields":rows})
    return {"schema":"geo-obs-h11-gfs-phase/0.1","cycle":"2026-12-19T18:00:00Z","target":["2026-12-20T09:00:00Z","2026-12-20T12:00:00Z"],"source_receipts":{k:v[3] for k,v in PINS.items()},"rows":out,
        "operational":False,"physical_validation":False,"ledger_eligible":False,
        "limitations":["Synthetic dry 120 mm/-8 C initial state. Three prescribed precipitation partitions, not probability or true phase, not guaranteed outcome bounds. Rain at 0 C, uniform three-hour input.",
            "Exact split nominal Gaussian support; no local elevation correction or atmospheric reanalysis. Lower SW projection scenario and isotropic LW sky plus assumed surrounding -10 C/emissivity .99.",
            "Unchanged H11 gravity-only hydraulic/skin model, no capillary solver promotion, no observed forecast validation. Partial states excluded from final averages."]}

def self_test():
    assert phase(2.,0.)==(0.,2.) and phase(2.,1.)==(2.,0.) and phase(2.,.5)==(1.,1.)
    try:phase(1.,1.1)
    except ValueError:pass
    else:raise AssertionError("invalid phase accepted")

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");p.add_argument("--sw",type=Path);p.add_argument("--met",type=Path);p.add_argument("--rad",type=Path);a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    d=run(a.sw,a.met,a.rad);d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    print("GFS phase",[(x["site"],x["scenarios"]) for x in d["rows"]])
if __name__=="__main__":main()
