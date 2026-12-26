"""Prepara, ejecuta y resume el caso Col de Porte 1996-97 de SURFEX/SnowPappus. Experimental.

No contiene código de SURFEX: necesita una copia extraída y compilada fuera del repositorio (ver docs/NIVO-SNOWPAPPUS.md).
Sustituye al preparador original, que no compila con esa versión, con sus mismas hipótesis: presión fija de 840 hPa,
80 % de radiación directa y 20 % difusa. Solo usa la biblioteca estándar.
"""
import argparse
import json
import math
import subprocess
from datetime import date, timedelta
from pathlib import Path

STEPS, START, SITE = 5952, date(1996, 10, 6), ("5.77", "45.30", "1340.", "2.", "2.")
SOURCE_SHA256 = "b7ebb0b455480e4858bb1be9ad4d1cd646548b82617dbce40401d1e3c58da52e"
PRESSURE, DIRECT = 84000., .8
CROCUS = "CSNOW = 'CRO', NSNOW_LAYER = 50"
PAPPUS = "LSNOWPAPPUS = T, CSNOWPAPPUSERODEPO = '{}'"
# nombre: (esquema de nieve, opciones del módulo, factor del viento)
CASES = {"D95": ("CSNOW = 'D95'", "", 1), "3-L": ("CSNOW = '3-L'", "", 1), "CROCUS": (CROCUS, "", 1),
         "CROCUS_CON_MODULO": (CROCUS, PAPPUS.format("ERO"), 1),
         **{f"VIENTO_X4_{k}": (CROCUS, PAPPUS.format(v) if v else "", 4)
            for k, v in (("APAGADO", ""), ("SIN_TRANSPORTE", "NON"), ("EROSION", "ERO"), ("DEPOSITO", "DEP"))}}


def saturation_pressure(kelvin):
    """Presión de vapor saturante (Pa), Goff-Gratch como en el preparador original."""
    ratio = kelvin/273.16
    ten = math.log(10)
    z = ten*(10.79574*(1-1/ratio)+1.50475e-4*(1-math.exp(-8.2969*ten*(ratio-1)))
             + .42873e-3*(math.exp(4.76955*ten*(1-1/ratio))-1)+.78614)+5.028*math.log(1/ratio)
    return 100*math.exp(z)


def forcing(text, wind=1.):
    """Series horarias que lee SURFEX, a partir del archivo meteorológico original. Un hueco detiene el proceso."""
    out = {k: [] for k in ("TA", "QA", "WIND", "LW", "DIR_SW", "SCA_SW", "RAIN", "SNOW", "PS", "DIR", "CO2")}
    rows = [line.split() for line in text.splitlines()[2:] if line.strip()][:STEPS]
    if len(rows) != STEPS or rows[0][1] != f"{START:%Y%m%d}00":
        raise ValueError("unexpected meteorological file")
    for row in rows:
        sw, lw, total, solid, t, u, humidity = map(float, row[-7:])
        if -999. in (sw, lw, total, solid, t, u, humidity):
            raise ValueError("gap in the forcing")
        vapour = humidity/100*saturation_pressure(t)
        mixing = .62198*vapour/(PRESSURE-vapour)
        for key, value in (("TA", t), ("QA", mixing/(1+mixing)), ("WIND", u*wind), ("LW", lw), ("DIR_SW", DIRECT*sw),
                           ("SCA_SW", (1-DIRECT)*sw), ("RAIN", total*(1-solid)), ("SNOW", total*solid), ("PS", PRESSURE), ("DIR", 0.),
                           ("CO2", .00062)):
            out[key].append(value)
    return out


def options(text, scheme, module):
    if text.count("CSNOW = 'D95'") != 1:
        raise ValueError("unexpected namelist")
    return text.replace("CSNOW = 'D95'", scheme)+(f"\n&NAM_ISBA_SNOWn {module} /\n" if module else "")


def series(path):
    """Una serie diaria de SURFEX; Fortran escribe los exponentes con D."""
    return [float(x.replace("D", "E")) for x in path.read_text().split()]


def summary(depth, water, met):
    """Máximos y dos comprobaciones: sin valores perdidos y sin más agua que la caída."""
    if len(depth) != len(water) or not depth or any(x != x for x in depth+water):
        raise ValueError("incomplete run")
    fallen, excess, total = [3600*(a+b) for a, b in zip(met["SNOW"], met["RAIN"])], 0, 0.
    for day, w in enumerate(water):
        total += sum(fallen[24*day:24*day+24])
        excess += w > total+.5
    top, wet = depth.index(max(depth)), water.index(max(water))
    return {"days": len(depth), "max_depth_m": round(depth[top], 2), "max_depth_date": f"{START+timedelta(days=top+1)}",
            "max_water_mm": round(water[wet]), "max_water_date": f"{START+timedelta(days=wet+1)}",
            "days_with_snow": sum(x > .01 for x in depth), "final_water_mm": round(water[-1], 2), "days_above_fallen_water": excess}


def run(surfex, suffix, name, work):
    scheme, module, wind = CASES[name]
    here = work/name
    here.mkdir(parents=True)
    met = forcing((surfex/"MY_RUN/DATA/cdp9697/MET_CDP_9697.txt").read_text(), wind)
    for key, values in met.items():
        (here/f"Forc_{key}.txt").write_text("".join(f"{v:20.9f}\n" for v in values))
    head = ("1", str(STEPS), "3600.", str(START.year), str(START.month), str(START.day), "0.", *SITE)
    (here/"Params_config.txt").write_text("\n".join(head)+"\n")
    for source in [*(surfex/"MY_RUN/ECOCLIMAP").glob("*.bin"), *(surfex/"MY_RUN/DATA/CROCUS").glob("*.nc")]:
        (here/source.name).symlink_to(source.resolve())
    (here/"OPTIONS.nam").write_text(options((surfex/"MY_RUN/NAMELIST/cdp9697/OPTIONS.nam").read_text(), scheme, module))
    for program in ("PGD", "PREP", "OFFLINE"):
        done = subprocess.run([surfex/f"exe/{program}-{suffix}"], cwd=here, capture_output=True, text=True, errors="replace", timeout=600)
        if done.returncode or "ENDS CORRECTLY" not in done.stdout.upper():
            raise RuntimeError(f"{name}: {program} failed")
    return summary(series(here/"DSN_T_ISBA.TXT"), series(here/"WSN_T_ISBA.TXT"), met)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--surfex", type=Path, required=True, help="carpeta SURFEX extraída y compilada")
    p.add_argument("--suffix", required=True, help="sufijo de los ejecutables, p. ej. LXgfortran-SFX-V8-1-1-NOMPI-NOOMP-O2-X0")
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    doc = {"schema": "nivo-surfex-cdp/1", "source_sha256": SOURCE_SHA256, "suffix": a.suffix, "validated": False,
           "cases": {name: run(a.surfex, a.suffix, name, a.work) for name in CASES},
           "attribution": "SURFEX/SnowPappus v1.0, DOI 10.5281/zenodo.7687821, CC BY 4.0 (código CeCILL-C)"}
    a.out.write_text(json.dumps(doc, indent=1, ensure_ascii=False)+"\n", encoding="utf-8")
    for name, r in doc["cases"].items():
        print(name, r)


if __name__ == "__main__":
    main()
