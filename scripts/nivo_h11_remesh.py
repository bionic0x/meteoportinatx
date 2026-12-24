"""WFJ 144 h H11 replay with surface remeshing and overburden compaction (experimental shadow).

Same frozen forcing, initial state and solver step as nivo_h11_sixday. LEGACY must reproduce the
archived run before any other variant is reported. Parameters were fixed before the first run:
published Crocus settling law (Vionnet et al. 2012, GMD 5, 773-791) with the unobserved
grain-type factor set to one. Nothing is calibrated against WFJ.
"""
import argparse
import json
import math
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

import geo_obs_wfj_sno_initializer as h
from alp_h11_layer_enthalpy import WATER_DENSITY, diagnose, geometry
from geo05_snow_density_volume import ICE_DENSITY
from geo_obs_h11_hydraulic_skin import skin, step
from geo_obs_h11_mass_exchange import totals
from geo_obs_wfj_positive import LOCAL, STEP, forcing, metric, observations, source, utc
from nivo_h11_sixday import alpha, prepare, saturated_roundoff

ALTITUDE_M = 2540.
GRAVITY = 9.81
TOP_MAX_M = .02        # surface cell is halved above this depth
TOP_MIN_M = .005       # and joined to the next one below this depth
MAX_LAYERS = 80        # solver accepts at most 100
PROTECTED_TOP = 5      # cells never coarsened by the layer budget
ETA0, A_ETA, B_ETA, C_ETA = 7.62237e6, .1, .023, 250.
HOURS = 144
SNAPSHOTS = (143.5, 144.)
VARIANTS = {"LEGACY": (False, False, False), "REMESH": (True, False, False),
            "REMESH_COMPACT": (True, True, False), "REMESH_COMPACT_YEN": (True, True, True)}
# Used by nivo_h11_melt only, so the January benchmark above stays unchanged: (mesh, settle, Yen, melt).
FLAGS = {**{k: (*v, False) for k, v in VARIANTS.items()},
         "MELT": (True, True, False, True), "MELT_YEN": (True, True, True, True)}
# Published log of run 51130164020 (nivo_h11_sixday, 22-12-2026): TSS RMSE over 144 h.
ARCHIVED_RMSE = {"fixed08": 3.9227899083471756, "observed_sw": 3.892129872380004}


def merge(a, b):
    """Extensive sums; conductivity keeps the series thermal resistance."""
    depth = a["depth_m"] + b["depth_m"]
    resistance = a["depth_m"]/a["conductivity_w_m_k"] + b["depth_m"]/b["conductivity_w_m_k"]
    return {"mass_kg_m2": a["mass_kg_m2"]+b["mass_kg_m2"], "depth_m": depth,
            "conductivity_w_m_k": depth/resistance,
            "enthalpy_j_m2": a["enthalpy_j_m2"]+b["enthalpy_j_m2"]}


def dissimilarity(a, b):
    """Dimensionless: 50 kg/m3, 2 C or 10 cm of joint depth weigh the same. Wet and dry never mix."""
    x, y = diagnose(a), diagnose(b)
    if (x["liquid_kg_m2"] > 0) != (y["liquid_kg_m2"] > 0):
        return math.inf
    return (abs(a["mass_kg_m2"]/a["depth_m"]-b["mass_kg_m2"]/b["depth_m"])/50
            + abs(x["temperature_c"]-y["temperature_c"])/2 + (a["depth_m"]+b["depth_m"])/.1)


def remesh(layers, absorb_wet_top=False):
    """Resolve the surface and coarsen similar deep cells. Mass, depth and enthalpy are unchanged.

    absorb_wet_top also joins a vanishing wet surface cell to a dry one (local phase equilibrium).
    """
    out = [dict(x) for x in layers]
    while len(out) > 1 and out[0]["depth_m"] < TOP_MIN_M and (absorb_wet_top or dissimilarity(*out[:2]) < math.inf):
        out[:2] = [merge(*out[:2])]
    while out[0]["depth_m"] > TOP_MAX_M and len(out) < 100:
        half = {**out[0], **{k: out[0][k]/2 for k in ("mass_kg_m2", "depth_m", "enthalpy_j_m2")}}
        out[:1] = [half, dict(half)]
    while len(out) > MAX_LAYERS:
        cost, i = min((dissimilarity(out[i], out[i+1]), i) for i in range(PROTECTED_TOP, len(out)-1))
        if cost == math.inf:
            break
        out[i:i+2] = [merge(out[i], out[i+1])]
    before, after = totals(layers), totals(out)
    depth = math.fsum(x["depth_m"] for x in out)-math.fsum(x["depth_m"] for x in layers)
    if abs(after[0]-before[0]) > 1e-9 or abs(after[1]-before[1]) > 1e-5 or abs(depth) > 1e-12:
        raise ArithmeticError("remesh conservation")
    return out


def viscosity(density, temperature_c, liquid_kg_m2, depth_m):
    wet = 1/(1+60*liquid_kg_m2/(WATER_DENSITY*depth_m))
    return wet*ETA0*density/C_ETA*math.exp(-A_ETA*temperature_c+B_ETA*density)


def compact(layers, dt):
    """Settling under overburden: depth only; mass and enthalpy untouched, work of settling neglected."""
    if not math.isfinite(dt) or dt <= 0:
        raise ValueError("compaction timestep")
    out, above = [], 0.
    for i, x in enumerate(layers):
        d = diagnose(x)
        load = above if i else x["mass_kg_m2"]/2
        eta = viscosity(x["mass_kg_m2"]/x["depth_m"], d["temperature_c"], d["liquid_kg_m2"], x["depth_m"])
        depth = x["depth_m"]*math.exp(-GRAVITY*load*dt/eta)
        floor = d["ice_kg_m2"]/ICE_DENSITY+d["liquid_kg_m2"]/WATER_DENSITY
        out.append({**x, "depth_m": min(x["depth_m"], max(depth, floor))})
        above += x["mass_kg_m2"]
    return out


def melt_geometry(before, after, solid_input):
    """Melted ice takes its share of depth with it (constant ice density), as in Crocus and SNOWPACK.

    Without this the solver keeps the depth of a melting cell until its ice runs out. Refreezing adds
    no depth. solid_input: snow plus signed solid vapour received by the top cell in the step.
    """
    out = []
    for i, (old, new) in enumerate(zip(before, after)):
        d = diagnose(new)
        start = diagnose(old)["ice_kg_m2"]+(solid_input if i == 0 else 0.)
        ratio = min(1., d["ice_kg_m2"]/start) if start > 0 else 1.
        floor = d["ice_kg_m2"]/ICE_DENSITY+d["liquid_kg_m2"]/WATER_DENSITY
        out.append({**new, "depth_m": min(new["depth_m"], max(new["depth_m"]*ratio, floor))})
    return out


def with_yen(layers):
    return [{**x, "conductivity_w_m_k": h.conductivity(diagnose(x)["ice_kg_m2"]/x["depth_m"])} for x in layers]


def surface_limit(layers):
    """Explicit limit of the top cell including conduction to the skin (absent from geometry())."""
    diagnostics, g, limit = geometry(layers)
    top = layers[0]
    capacity = top["mass_kg_m2"]*h.CI
    skin_g = 2*top["conductivity_w_m_k"]/top["depth_m"]
    own = capacity/(skin_g+(g[0] if g else 0.))
    return own if limit is None else min(limit, own)


def replay(seq, initial, policy, variant, snow_fraction=lambda _: 1., routing=None):
    meshed, settling, yen, melting = FLAGS[variant]
    layers = remesh(initial, melting) if meshed else [dict(x) for x in initial]
    m0, e0 = totals(layers)
    external, flux, runoff, points, snapshots = [], [], [], [], {}
    status, elapsed, steps, smallest, most = "COMPLETE", 0., 0, 30., len(layers)
    for (_, a), (end, b) in zip(seq, seq[1:]):
        fa, fb = (saturated_roundoff(forcing(v, ALTITUDE_M)) for v in (a, b))
        off = 0.
        while off < 1800-1e-8:
            limit = surface_limit(layers) if meshed else geometry(layers)[2]
            stable = math.inf if limit is None else limit*.9
            dt = min(30., 1800-off, stable)
            if stable < .25 or steps >= 400000:
                status = "STEP_BUDGET_OR_STABILITY_LIMIT"
                break
            f = (off+dt/2)/1800
            met = saturated_roundoff({k: fa[k]+(fb[k]-fa[k])*f for k in fa})
            sw = a["ISWR"]+(b["ISWR"]-a["ISWR"])*f
            lw = a["ILWR"]+(b["ILWR"]-a["ILWR"])*f
            rs = alpha(a, policy)*a["ISWR"]*(1-f)+alpha(b, policy)*b["ISWR"]*f
            absorb = 1-rs/sw if sw > 0 else .2
            fallen, solid = b["PSUM"]*dt/1800, snow_fraction(b)
            before = layers
            q = step(layers, met, sw, lw, fallen*solid, fallen*(1-solid), dt,
                     absorptivity=min(1., max(0., absorb)), mixed_zero=melting,
                     **({} if routing is None else {"routing": routing}))
            if q["status"] != "COMPLETE":
                status = q["status"]
                break
            layers = q["layers"]
            if melting:
                layers = melt_geometry(before, layers, q["snow"]+q["skin"]["solid_vapor"])
            if settling:
                layers = compact(layers, dt)
            if yen:
                layers = with_yen(layers)
            if meshed:
                layers = remesh(layers, melting)
            off += dt
            elapsed += dt
            steps += 1
            smallest = min(smallest, stable)  # a short last step of the interval is not a stability limit
            most = max(most, len(layers))
            external.append(q["external_j_m2"])
            flux.append(q["snow"]+q["rain"]+q["vapor"]-q["runoff"])
            runoff.append(q["runoff"])
        if status != "COMPLETE":
            break
        sk = skin(layers, fb, b["ISWR"], b["ILWR"], min(30., smallest), absorptivity=1-alpha(b, policy),
                  mixed_zero=melting)
        points.append({"utc": utc(end), "skin_c": sk["skin_c"] if sk else None,
                       "observed_tss_c": None if b["TSS"] is None else b["TSS"]-273.15,
                       "swe_mm": totals(layers)[0], "observed_swe_mm": b["SWE_M"],
                       "hs_m": math.fsum(x["depth_m"] for x in layers), "observed_hs_m": b["HS"], "runoff_mm": math.fsum(runoff), "lysi_label": b["LYSI"]})
        if len(points)/2 in SNAPSHOTS:
            snapshots[str(len(points)/2)] = layers
    m, e = totals(layers)
    mr, er = m-m0-math.fsum(flux), e-e0-math.fsum(external)
    if abs(mr) > 1e-8 or abs(er) > 1e-4:
        raise ArithmeticError("trajectory conservation")

    def pairs(model, observed):
        return [(p[model], p[observed]) for p in points if p[model] is not None and p[observed] is not None]
    complete = len(points) == len(seq)-1
    return {"variant": variant, "policy": policy, "status": status, "complete": complete,
            "elapsed_seconds": elapsed, "steps": steps, "minimum_dt_seconds": smallest, "max_layers": most,
            "mass_residual": mr, "energy_residual": er, "runoff_mm": math.fsum(runoff),
            # Partial trajectories get no score: comparing different supports would mislead.
            "tss": metric(pairs("skin_c", "observed_tss_c")) if complete else {"n": 0, "status": "UNKNOWN"},
            "hs": metric(pairs("hs_m", "observed_hs_m")) if complete else {"n": 0, "status": "UNKNOWN"},
            "swe": metric(pairs("swe_mm", "observed_swe_mm")) if complete else {"n": 0, "status": "UNKNOWN"},
            "final": {**points[-1], "layers": len(layers), "top_layer_m": layers[0]["depth_m"],
                      "thickest_layer_m": max(x["depth_m"] for x in layers)} if complete else None,
            "points": points, "profiles": snapshots}


def manual_profiles(files, start, end):
    """Every traditional CAAML profile of the archive recorded after start and up to end."""
    found = []
    for name, raw in sorted(files.items()):
        if "TraditionalProfiles/" not in name or not name.endswith(".caaml"):
            continue
        root = ET.fromstring(raw)
        stamp = root.find(".//c:recordTime/c:TimeInstant/c:timePosition", h.NS)
        m = root.find(".//c:SnowProfileMeasurements", h.NS)
        if stamp is None or m is None:
            continue
        t = datetime.fromisoformat(stamp.text)
        if t.tzinfo is None or not start < t <= end:
            continue
        if m.get("dir") != "top down":
            raise ValueError("CAAML direction")
        found.append({"file": name, "sha256": h.sha(raw), "utc_label": t.isoformat(),
            "depth_m": h.number(m, "c:profileDepth", "cm")/100,
            "temperature": [(h.number(x, "c:depth", "cm")/100, h.number(x, "c:snowTemp", "degC"))
                            for x in m.findall("c:tempProfile/c:Obs", h.NS)],
            "density": [(h.number(x, "c:depthTop", "cm")/100, h.number(x, "c:thickness", "cm")/100,
                         h.number(x, "c:density", "kgm-3")) for x in m.findall("c:densityProfile/c:Layer", h.NS)]})
    return found


def against_manual(layers, manual):
    """Interior temperature and bulk density at equal depth below the surface and at equal height."""
    total = math.fsum(x["depth_m"] for x in layers)
    top, mids, spans = 0., [], []
    for x in layers:
        mids.append((top+x["depth_m"]/2, diagnose(x)["temperature_c"]))
        spans.append((top, top+x["depth_m"], x["mass_kg_m2"]/x["depth_m"]))
        top += x["depth_m"]

    def temperature(z):
        if z <= mids[0][0]:
            return mids[0][1]
        return mids[-1][1] if z >= mids[-1][0] else h.interp(mids, z)

    def density(a, b):
        return math.fsum(max(0., min(b, y)-max(a, x))*rho for x, y, rho in spans)/(b-a)
    result = {"model_depth_m": total, "manual_depth_m": manual["depth_m"]}
    for frame, shift in (("depth", 0.), ("height", total-manual["depth_m"])):
        t = [(temperature(z+shift), v) for z, v in manual["temperature"] if z > 0 and 0 <= z+shift <= total]
        r = [(density(z+shift, z+shift+d), v) for z, d, v in manual["density"] if z+shift >= 0 and z+shift+d <= total+1e-9]
        result[frame] = {"temperature": metric(t), "temperature_available": sum(z > 0 for z, _ in manual["temperature"]),
                         "density": metric(r), "density_available": len(manual["density"])}
    return result


def job(args):
    seq, initial, policy, variant, manuals = args
    try:
        run = replay(seq, initial, policy, variant)
    except (ValueError, ArithmeticError) as exc:
        return {"variant": variant, "policy": policy, "status": "UNKNOWN", "complete": False,
                "error_type": type(exc).__name__, "reason": str(exc)[:250]}
    run["manual"] = [{"file": m["file"], "utc_label": m["utc_label"], "snapshot_h": k, **against_manual(v, m)}
                     for m in manuals for k, v in run["profiles"].items()] if run["complete"] else []
    return run


def legacy_reproduced(runs):
    got = {r["policy"]: r["tss"]["rmse"] for r in runs if r["variant"] == "LEGACY" and r["complete"]}
    return set(got) == set(ARCHIVED_RMSE) and all(abs(got[k]-v) < 1e-9 for k, v in ARCHIVED_RMSE.items())


def same_manual_support(runs):
    """Interior errors are comparable only if every variant used the same manual points."""
    seen = {tuple((m["file"], m["snapshot_h"], f, q, m[f][q]["n"]) for m in r.get("manual", ())
                  for f in ("depth", "height") for q in ("temperature", "density")) for r in runs}
    return len(seen) == 1 and seen != {()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", required=True)
    p.add_argument("--profile", required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    raw = source(a.archive)
    _, files = h.original(a.profile)
    h.verified(a.profile)
    initial, _, info = h.parse_sno(files[h.SNO])
    end = h.START+timedelta(hours=HOURS)
    seq = [(t, v) for t, v in observations(raw)[2] if h.START <= t <= end]
    if len(seq) != 2*HOURS+1 or any(y[0]-x[0] != STEP for x, y in zip(seq, seq[1:])):
        raise ValueError("native 144h support")
    seq, audit = prepare(seq)
    manuals = manual_profiles(files, (end-timedelta(hours=1)).replace(tzinfo=LOCAL), end.replace(tzinfo=LOCAL))
    with ProcessPoolExecutor() as pool:
        runs = list(pool.map(job, [(seq, initial, policy, variant, manuals)
                                   for variant in VARIANTS for policy in ARCHIVED_RMSE]))
    ok, support = legacy_reproduced(runs), same_manual_support(runs)
    report = {"schema": "nivo-h11-remesh/1", "initial_state": info, "source_sha256": h.sha(raw),
              "profile_zip_sha256": h.ZIP, "qc_adjustments": len(audit), "legacy_reproduced": ok,
              "same_manual_support": support,
              "manual_profiles": manuals, "runs": runs, "operational": False, "physical_validation": False,
              "ledger_eligible": False,
              "limitations": ["One episode already seen in earlier runs: development contrast, not independent validation.",
                  "Fixed fresh-snow density 150 kg/m3, zero basal flux, unobserved grain factor f2=1, settling work neglected.",
                  "Manual profile at 143.75 h is bracketed by 143.5 and 144 h snapshots, never time-interpolated.",
                  "Equal-depth and equal-height comparisons differ while model and observed depths differ; both reported."]}
    with a.out.open("x") as f:
        json.dump(report, f, allow_nan=False)
        f.write("\n")
    print("MANUAL", json.dumps([{k: m[k] for k in ("file", "utc_label", "depth_m")} for m in manuals]))
    for r in runs:
        print("RUN", json.dumps({k: v for k, v in r.items() if k not in ("points", "profiles")}))
    print("LEGACY_REPRODUCED", ok, "SAME_MANUAL_SUPPORT", support)
    return 0 if ok and support and all(r["complete"] for r in runs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
