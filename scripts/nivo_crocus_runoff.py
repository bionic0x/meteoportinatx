"""Crocus frente a H11 en las ventanas de deshielo de Weissfluhjoch, con el agua medida por el lisímetro. Experimental.

Crocus recibe lo mismo que H11: tiempo observado, espesor, densidad y estado inicial (seco o húmedo). Protocolo y límites en
docs/NIVO-CROCUS-H11.md. Necesita SURFEX compilado sin MPI fuera del repositorio (docs/NIVO-SNOWPAPPUS.md).
"""
import argparse
import json
import math
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import nivo_h11_drainage as h11
import nivo_h11_melt as melt
from geo_obs_spatial_operator import sha
from geo_obs_wfj_positive import observations, source, utc
from geo_obs_wfj_replay import forcing
from nivo_h11_multiday import alpha, saturated_roundoff
from nivo_h11_remesh import ALTITUDE_M
from nivo_surfex_cdp import SOURCE_SHA256, series

PROTOCOL = {
    "layers": 50, "grain_optical_diameter_m": 2*h11.PROTOCOL["equivalent_sphere_radius_mm"]*1e-3, "sphericity": 1.,
    "soil_c": 0., "wind_height_above_ground_m": 5., "direct_fraction": .8, "output_s": 300,  # el paso del modelo: la salida es instantánea y con 30 min se pierden pulsos de agua
   
    # Crocus calcula su albedo; H11 usa la radiación reflejada observada. En OBS_SW se corrige la entrante para que ambos absorban lo mismo.
    # SAME: el mismo 5 % en masa que H11, que es justo la retención de H11. FULL: la retención propia de Crocus, su equivalente.
    "runs": {"CROCUS_SAME": ["SAME", True], "CROCUS_FULL": ["FULL", True], "CROCUS_FULL_OWN_ALBEDO": ["FULL", False]},
    "primary": ["CROCUS_SAME", "CROCUS_FULL"], "albedo_passes": 3, "crocus_pore_retention": .05, "ice_density_kg_m3": 917.,
    "verdict": "one per error (24 h, 3 h): a winner needs the 95 % intervals by year of both primary runs on the same side of zero",
    "minimum_common_fraction": .9, "maximum_balance_mm": .1}
FROZEN = Path(__file__).resolve().parents[1]/"docs/datos/geo-obs/nivo-crocus-h11-congelado-20261226.json"
FIELDS = ("WSN_T_ISBA", "DSN_T_ISBA", "SNOMLT_ISBA", "LES_ISBA", "LESL_ISBA", "SWD_ISBA", "SWU_ISBA")
MELTING_K, LATENT = 273.16, 2.8345e6-2.5008e6  # las de SURFEX
PER_LABEL = 1800//PROTOCOL["output_s"]
SITE = (9.81, 46.83, ALTITUDE_M)


def liquid(rho, start):
    """Agua inicial (kg/m3) de la nieve húmeda; la densidad total incluye el agua."""
    if start == "SAME":
        return rho*melt.PROTOCOL["liquid_mass_fraction_ripe"]
    share, ice = PROTOCOL["crocus_pore_retention"], PROTOCOL["ice_density_kg_m3"]
    # w = share*1000*(1-(rho-w)/ice)
    return share*1000*(1-rho/ice)/(1-share*1000/ice)


def initial(hs, rho, state):
    """Nieve uniforme, como melt.column: mismo espesor, masa y calor."""
    n = PROTOCOL["layers"]
    rows = {"XWSNOW": hs*rho/n, "XRSNOW": rho, "XTSNOW": MELTING_K+(0. if state == "RIPE" else melt.PROTOCOL["cold_c"]),
            "XSG1SNOW": PROTOCOL["grain_optical_diameter_m"], "XSG2SNOW": PROTOCOL["sphericity"], "XHISTSNOW": 0., "XAGESNOW": 30.}
    return f"CSNOW = 'CRO', NSNOW_LAYER = {n}, LSNOW_IDEAL = T, "+", ".join(f"{k} = {n}*{v:.8g}" for k, v in rows.items())


def moisten(prep, water):
    """SURFEX lee el agua inicial de la nieve (XLWCSNOW) pero no la usa: se añade su calor latente al estado inicial, capa a capa."""
    text, n = re.subn(r"(&NATURE HSN_VEG\d+P1 *\n[^\n]*\n)( *)(-[\d.]+D[+-]\d+)",
                      lambda m: m[1]+m[2]+f"{float(m[3].replace('D', 'E'))+LATENT*water:.8E}".replace("E", "D"), prep)
    if n != PROTOCOL["layers"]:
        raise ValueError("unexpected initial state")
    return text


def namelist(text, hs, rho, state, start):
    soil = MELTING_K+PROTOCOL["soil_c"]
    for old, new in (("LSURF_BUDGET = T ", "LSURF_BUDGET = T, LRAD_BUDGET = T "), ("CSNOW = 'D95'", initial(hs, rho, state)), ("= 288.71", f"= {soil}"), ("XUNIF_ZS  = 1340.", f"XUNIF_ZS = {ALTITUDE_M}"),
                     ("XTSTEP_OUTPUT = 86400.", f"XTSTEP_OUTPUT = {PROTOCOL['output_s']}."), ("LPRINT  = T", "LPRINT = T, LSET_FORC_ZS = T"),
                     ("NYEAR  = 1996", f"NYEAR = {start.year}"), ("NMONTH = 10", f"NMONTH = {start.month}"), ("NDAY   = 06", f"NDAY = {start.day}"),
                     ("XTIME  = 0.", f"XTIME = {start.hour*3600+start.minute*60}."), ("XLONMIN = 5.77", f"XLONMIN = {SITE[0]}"),
                     ("XLONMAX = 5.77", f"XLONMAX = {SITE[0]+.01}"), ("XLATMIN = 45.30", f"XLATMIN = {SITE[1]}"),
                     ("XLATMAX = 45.30", f"XLATMAX = {SITE[1]+.01}")):
        if old not in text:
            raise ValueError("unexpected namelist: "+old)
        text = text.replace(old, new)
    return text+"\n&NAM_WRITE_DIAG_SURFn LSELECT = T, CSELECT = "+", ".join(f"'{v}'" for v in FIELDS)+" /\n"


def weather(seq, incoming):
    """Un registro por etiqueta de media hora; la precipitación es la acumulada hasta la etiqueta, como en H11."""
    out = {k: [] for k in ("TA", "QA", "WIND", "LW", "DIR_SW", "SCA_SW", "RAIN", "SNOW", "PS", "DIR", "CO2")}
    for (_, v), sw in zip(seq, incoming):
        met = saturated_roundoff(forcing(v, ALTITUDE_M))
        vapour, pressure = 611.2*math.exp(17.67*met["dewpoint_c"]/(met["dewpoint_c"]+243.5)), met["pressure_hpa"]*100
        solid = melt.solid(v)
        for key, value in (("TA", v["TA"]), ("QA", .622*vapour/(pressure-.378*vapour)), ("WIND", v["VW"]), ("LW", v["ILWR"]),
                           ("DIR_SW", sw*PROTOCOL["direct_fraction"]), ("SCA_SW", sw*(1-PROTOCOL["direct_fraction"])),
                           ("RAIN", v["PSUM"]*(1-solid)/1800), ("SNOW", v["PSUM"]*solid/1800), ("PS", pressure), ("DIR", 0.), ("CO2", .00062)):
            out[key].append(value)
    return out


def execute(surfex, suffix, here, seq, hs, rho, state, wet, incoming):
    start = datetime.fromisoformat(utc(seq[0][0]))
    here.mkdir(parents=True)
    for key, values in weather(seq, incoming).items():
        (here/f"Forc_{key}.txt").write_text("".join(f"{v:.9f}\n" for v in values))
    height = max(1., PROTOCOL["wind_height_above_ground_m"]-hs)
    (here/"Params_config.txt").write_text("\n".join(["1", str(len(seq)), "1800.", str(start.year), str(start.month), str(start.day),
        f"{start.hour*3600+start.minute*60}."]+[f"{v:15.8f}" for v in (*SITE, height, height)])+"\n")
    for item in [*(surfex/"MY_RUN/ECOCLIMAP").glob("*.bin"), *(surfex/"MY_RUN/DATA/CROCUS").glob("*.nc")]:
        (here/item.name).symlink_to(item.resolve())
    (here/"OPTIONS.nam").write_text(namelist((surfex/"MY_RUN/NAMELIST/cdp9697/OPTIONS.nam").read_text(), hs, rho, state, start))
    for program in ("PGD", "PREP", "OFFLINE"):
        done = subprocess.run([surfex/f"exe/{program}-{suffix}"], cwd=here, capture_output=True, text=True, errors="replace", timeout=300)
        if done.returncode or "ENDS CORRECTLY" not in done.stdout.upper():
            raise RuntimeError(f"{here.name}: {program} failed")
        if program == "PREP" and state == "RIPE":
            (here/"PREP.txt").write_text(moisten((here/"PREP.txt").read_text(), liquid(rho, wet)))
    out = {k: series(here/f"{k}.TXT") for k in FIELDS}
    if any(len(v) != (len(seq)-1)*PER_LABEL or any(x != x for x in v) for v in out.values()):
        raise ValueError(f"{here.name}: incomplete output")
    return out


def absorbed(v):
    return v["ISWR"]*(1-alpha(v, melt.PROTOCOL["albedo"]))


def attempt(args):
    """Un fallo de Crocus deja la ventana incompleta; no detiene las demás ni se sustituye."""
    try:
        return {"complete": True, **simulate(args)}
    except (RuntimeError, ValueError, ArithmeticError, subprocess.TimeoutExpired) as exc:
        return {"complete": False, "reason": f"{type(exc).__name__}: {exc}"[:200]}


def simulate(args):
    surfex, suffix, work, name, seq, lead, hs, rho, state, run = args
    wet, observed = PROTOCOL["runs"][run]
    incoming, out = [v["ISWR"] for _, v in seq], None
    for turn in range(1+(PROTOCOL["albedo_passes"] if observed else 0)):
        if turn:
            # El albedo de la etiqueta k es el de la salida k; el de la primera etiqueta, el de la salida siguiente.
            model = [u/d if d > 1 else None for u, d in zip(out["SWU_ISBA"][PER_LABEL-1::PER_LABEL], out["SWD_ISBA"][PER_LABEL-1::PER_LABEL])]
            model = [model[0], *model]
            incoming = [absorbed(v)/(1-a) if a is not None and a < .97 else v["ISWR"] for (_, v), a in zip(seq, model)]
        out = execute(surfex, suffix, work/f"{name}-{run}-{turn}", seq, hs, rho, state, wet, incoming)
    flow = [x*PROTOCOL["output_s"] for x in out["SNOMLT_ISBA"]]
    # Balance de toda la serie: lo que entra menos lo que sale tiene que ser el cambio de agua en la nieve.
    vapour = sum(x/2.8345e6+y/2.5008e6 for x, y in zip(out["LES_ISBA"], out["LESL_ISBA"]))*PROTOCOL["output_s"]
    fallen = math.fsum(v["PSUM"] for _, v in seq[1:])
    balance = out["WSN_T_ISBA"][-1]-hs*rho-(fallen-vapour-math.fsum(flow))
    if abs(balance) > PROTOCOL["maximum_balance_mm"]:
        raise ArithmeticError(f"{name} {run}: water balance {balance:.2f} mm")
    last = [math.fsum(flow[k:k+PER_LABEL]) for k in range(lead*PER_LABEL, len(flow), PER_LABEL)]
    target = math.fsum((absorbed(x)+absorbed(y))/2*PER_LABEL for (_, x), (_, y) in zip(seq, seq[1:]))
    net = math.fsum(d-u for d, u in zip(out["SWD_ISBA"], out["SWU_ISBA"]))
    return {"runoff_mm": math.fsum(last), "runoff_3h_mm": h11.thirds(last), "hs_change_m": out["DSN_T_ISBA"][-1]-out["DSN_T_ISBA"][lead*PER_LABEL-1],
            "balance_mm": balance, "absorbed_ratio": net/target if target else None}


def compare(results, h11_runs, planned):
    """Errores emparejados por ventana; negativo significa que H11 se equivoca menos."""
    common = [k for k in results if k in h11_runs and all(x["complete"] for x in results[k]["runs"].values())]
    if not common:
        return {"planned": planned, "common": 0, "verdict": dict.fromkeys(("24h", "3h"), "UNKNOWN")}

    def errors(r, k):
        seen = results[k]
        return {"24h": abs(r["runoff_mm"]-seen["observed_mm"]),
                "3h": math.fsum(abs(p-o) for p, o in zip(r["runoff_3h_mm"], seen["observed_3h_mm"]))/8}
    out = {"planned": planned, "common": len(common), "observed_mean_mm": math.fsum(results[k]["observed_mm"] for k in common)/len(common),
           "models": {}, "h11_minus_crocus": {}}
    for name in ("H11", *PROTOCOL["runs"]):
        rows = [(h11_runs[k] if name == "H11" else results[k]["runs"][name], k) for k in common]
        out["models"][name] = {"mean_mm": math.fsum(r["runoff_mm"] for r, _ in rows)/len(rows),
                               **{f"mae_{q}_mm": math.fsum(errors(r, k)[q] for r, k in rows)/len(rows) for q in ("24h", "3h")}}
    for name in PROTOCOL["runs"]:
        for q in ("24h", "3h"):
            groups = {}
            for k in common:
                groups.setdefault(results[k]["year"], []).append(errors(h11_runs[k], k)[q]-errors(results[k]["runs"][name], k)[q])
            out["h11_minus_crocus"][f"{q} {name}"] = melt.gain(groups)
    out["verdict"] = {}
    for q in ("24h", "3h"):
        limits = [out["h11_minus_crocus"][f"{q} {name}"]["ci95_by_year"] for name in PROTOCOL["primary"]]
        out["verdict"][q] = ("UNKNOWN" if len(common) < PROTOCOL["minimum_common_fraction"]*planned or None in limits else
                             "H11_BETTER" if all(x[1] < 0 for x in limits) else
                             "CROCUS_BETTER" if all(x[0] > 0 for x in limits) else "NOT_DISTINGUISHED")
    return out


def identity(report):
    """Protocolo, código propio y resultados de H11 con los que se congela la prueba."""
    return {"protocol": PROTOCOL, "h11_report_sha256": sha(report.read_bytes()), "code_sha256": h11.fingerprints()}


def prepare(rows, windows):
    index = {utc(t): i for i, (t, _) in enumerate(rows)}
    out = []
    for w in windows:
        i = index[w["start_utc"]]
        try:
            seq, lead, before, during = h11.window(rows, i)
        except ValueError:
            continue
        j = i-lead
        rho, _ = melt.density(rows[max(0, j-21*48-1):j+1], rows[j][0])
        out.append((w, seq, lead, rho, h11.target(rows, i, seq, lead, before, during)))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("seen", "freeze", "evaluate"))
    p.add_argument("--archive")
    p.add_argument("--h11", type=Path, required=True, help="informe de nivo_h11_drainage para las mismas ventanas")
    p.add_argument("--surfex", type=Path)
    p.add_argument("--suffix")
    p.add_argument("--work", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--limit", type=int)
    a = p.parse_args()
    if a.mode == "freeze":
        FROZEN.write_text(json.dumps(identity(a.h11), indent=1)+"\n", encoding="utf-8")
        return
    if a.mode == "evaluate" and (a.limit or json.loads(FROZEN.read_text(encoding="utf-8")) != identity(a.h11)):
        raise ValueError("protocol, code or H11 results changed after freezing")
    raw = source(a.archive)
    rows = observations(raw)[2]
    manifest = json.loads((h11.MANIFEST if a.mode == "evaluate" else melt.WINDOWS).read_text(encoding="utf-8"))
    if manifest["source_member_sha256"] != sha(raw):
        raise ValueError("frozen source identity")
    ready = prepare(rows, manifest["windows"][:a.limit])
    jobs = [(a.surfex, a.suffix, a.work, w["start_utc"][:10], seq, lead, seq[0][1]["HS"], rho, t["state"], run)
            for w, seq, lead, rho, t in ready for run in PROTOCOL["runs"]]
    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(attempt, jobs))
    n = len(PROTOCOL["runs"])
    results = {w["start_utc"]: {"year": w["year"], "state": t["state"], **{k: t[k] for k in ("observed_mm", "observed_3h_mm")},
                                "runs": dict(zip(PROTOCOL["runs"], done[n*k:n*k+n]))} for k, (w, *_, t) in enumerate(ready)}
    report = json.loads(a.h11.read_text(encoding="utf-8"))
    if report["mode"] != a.mode:
        raise ValueError("other H11 report")
    mine = {r["start_utc"]: r for r in report["runs"] if r["law"] == "CALONNE" and r["complete"]}
    for k, w in results.items():
        w["h11"] = {q: mine[k][q] for q in ("runoff_mm", "runoff_3h_mm")} if k in mine else None
    summary = compare(results, mine, len(manifest["windows"][:a.limit]))
    print(json.dumps(summary, indent=1))
    if a.out:
        a.out.write_text(json.dumps({"schema": "nivo-crocus-runoff/1", "mode": a.mode, "protocol": PROTOCOL, "suffix": a.suffix,
            "crocus_source_sha256": SOURCE_SHA256, "source_member_sha256": sha(raw), "summary": summary, "windows": results,
            "operational": False, "attribution": "Crocus en SURFEX/SnowPappus v1.0, DOI 10.5281/zenodo.7687821, CC BY 4.0 (código CeCILL-C). "
                                                  "Datos de Weissfluhjoch © WSL/SLF, ODbL 1.0"}, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
