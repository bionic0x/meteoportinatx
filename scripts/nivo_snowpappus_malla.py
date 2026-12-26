"""Prueba de conservación de SnowPappus en una malla pequeña con meteorología artificial. Experimental.

Necesita SURFEX compilado con MPI fuera del repositorio (docs/NIVO-SNOWPAPPUS.md): sin MPI el modelo no mueve nieve entre celdas.
El viento sopla en una dirección, cambia de celda en celda y es nulo en los bordes, para que nada entre ni salga de la malla.
Solo usa la biblioteca estándar.
"""
import argparse
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nivo_surfex_cdp import CROCUS, PAPPUS, SOURCE_SHA256, options, series  # noqa: E402

LONG, SHORT, CELL, HOURS, FALL = 9, 4, 250., 140, 30  # celdas, m, horas en total y horas de nevada
FACTOR = (0, 1, 3, 4, 4, 2, 1, 0, 0)  # viento relativo a lo largo de su recorrido; 12 m/s donde vale 4
STEP = 300  # s; el paso del modelo, para no perder transporte entre salidas
SUBLIMATION = 2.8345e6  # J/kg
# nombre: (viento del oeste, opción de transporte, procesos). El modelo reparte filas: solo el viento del norte cruza procesos.
CASES = {"OESTE": (True, "DIV", 1), "SIN_TRANSPORTE": (True, "NON", 1), "NORTE": (False, "DIV", 1), "NORTE_2_PROCESOS": (False, "DIV", 2)}


def along(west):
    """Posición de cada celda a lo largo del viento; las filas van de sur a norte."""
    if west:
        return [i for _ in range(SHORT) for i in range(LONG)]
    return [LONG-1-j for j in range(LONG) for _ in range(SHORT)]


def weather(west):
    """-10 °C, sin sol ni lluvia: nevada de 5 mm/h con viento flojo (30 h; el modelo aplica 29) y después viento."""
    place = along(west)
    out = {k: [[v]*len(place)]*HOURS for k, v in (("TA", 263.15), ("QA", .0018), ("LW", 240.), ("DIR_SW", 0.), ("SCA_SW", 0.), ("RAIN", 0.),
                                                 ("PS", 84000.), ("CO2", .00062), ("DIR", 270. if west else 0.))}
    out["SNOW"] = [[5/3600 if h < FALL else 0.]*len(place) for h in range(HOURS)]
    out["WIND"] = [[(.5 if h < FALL else 3.)*FACTOR[p] for p in place] for h in range(HOURS)]
    return out


def namelist(text, west, mode):
    nx, ny = (LONG, SHORT) if west else (SHORT, LONG)
    text, n = re.subn(r"&NAM_LONLAT_REG.*?\n/\n", f"&NAM_CARTESIAN XLAT0=45.30, XLON0=5.77, NIMAX={nx}, NJMAX={ny}, XDX={CELL}, XDY={CELL} /\n",
                      options(text, CROCUS, PAPPUS.format(mode)), flags=re.S)
    if n != 1:
        raise ValueError("unexpected namelist")
    # Sin LSHADOWS_SLOPE el modelo no lee las dimensiones de la malla y se detiene.
    for old, new in (("CGRID = 'LONLAT REG'", "CGRID = 'CARTESIAN'"), ("LPRINT  = T", "LPRINT = T, LSHADOWS_SLOPE = T"),
                     ("XTSTEP_OUTPUT = 86400.", f"XTSTEP_OUTPUT = {STEP}."), ("= 288.71", "= 268.15")):
        if old not in text:
            raise ValueError("unexpected namelist")
        text = text.replace(old, new)
    return text


def profiles(rows, west):
    """Media de las filas equivalentes: una columna por posición a lo largo del viento."""
    place = along(west)
    return [[sum(v for v, p in zip(row, place) if p == k)/SHORT for k in range(LONG)] for row in rows]


def balance(water, still, flux, sublimated, sublimated_still):
    """Conservación en kg/m² sumados por posición: lo que la malla pierde de más debe ser sublimación."""
    total = [sum(r) for r in (water[-1], still[-1])]
    extra = (sum(map(sum, sublimated))-sum(map(sum, sublimated_still)))*STEP/SUBLIMATION
    moved = sum(max(0, row[k]-(row[k-1] if k else 0)) for row in flux for k in range(LONG))*STEP/CELL
    if moved <= 0:
        raise ValueError("no snow moved")
    lost = total[1]-total[0]
    # Celda a celda: el agua cambia lo que entra menos lo que sale, menos la sublimación; así una fuga no se compensa con otra.
    # La nevada es la del caso sin transporte.
    def fallen(k, rows, dry, out):
        return rows[-1][k]-rows[0][k]+sum(STEP*((o[k]-(o[k-1] if k else 0))/CELL+d[k]/SUBLIMATION) for o, d in zip(out[1:], dry[1:]))
    calm = [[0.]*LONG]*len(still)
    cell = [abs(fallen(k, water, sublimated, flux)-fallen(k, still, sublimated_still, calm)) for k in range(LONG)]
    return {"moved": round(moved, 1), "lost_with_transport": round(lost, 3), "extra_sublimation": round(extra, 3),
            "unexplained_percent_of_moved": round(100*abs(lost-extra)/moved, 4),
            "max_unexplained_in_a_cell": round(max(cell), 4)}


def run(surfex, suffix, name, work):
    west, mode, ranks = CASES[name]
    here = work/name
    here.mkdir(parents=True)
    for key, rows in weather(west).items():
        (here/f"Forc_{key}.txt").write_text("".join(" ".join(f"{v:.9f}" for v in row)+"\n" for row in rows))
    cells = LONG*SHORT
    head = [str(cells), str(HOURS), "3600.", "1996", "10", "6", "0."]+["".join(f"{v:15.8f}"*cells) for v in (5.77, 45.30, 1340., 2., 2.)]
    (here/"Params_config.txt").write_text("\n".join(head)+"\n")
    for source in [*(surfex/"MY_RUN/ECOCLIMAP").glob("*.bin"), *(surfex/"MY_RUN/DATA/CROCUS").glob("*.nc")]:
        (here/source.name).symlink_to(source.resolve())
    (here/"OPTIONS.nam").write_text(namelist((surfex/"MY_RUN/NAMELIST/cdp9697/OPTIONS.nam").read_text(), west, mode))
    for program in ("PGD", "PREP", "OFFLINE"):
        command = ["mpirun", "--allow-run-as-root", "--oversubscribe", "-np", str(ranks if program == "OFFLINE" else 1), str(surfex/f"exe/{program}-{suffix}")]
        done = subprocess.run(command, cwd=here, capture_output=True, text=True, errors="replace", timeout=600)
        if done.returncode or "ENDS CORRECTLY" not in done.stdout.upper():
            raise RuntimeError(f"{name}: {program} failed")
    out = {}
    for key in ("WSN_T_ISBA", "QT_TOT_ISBA", "LES_ISBA"):
        flat = series(here/f"{key}.TXT")
        if len(flat) % cells or len(flat)//cells < (HOURS-1)*3600//STEP or any(v != v for v in flat):
            raise ValueError(f"{name}: incomplete {key}")
        out[key] = [flat[i:i+cells] for i in range(0, len(flat), cells)]
    return out


def difference(a, b):
    if len(a) != len(b):
        raise ValueError("different lengths")
    return round(max(abs(x-y) for p, q in zip(a, b) for x, y in zip(p, q)), 6)


def report(runs):
    p = {name: {k: profiles(v, CASES[name][0]) for k, v in r.items()} for name, r in runs.items()}
    west, still = p["OESTE"], p["SIN_TRANSPORTE"]
    return {"wind_factor": FACTOR, "final_water_mm": {n: [round(v, 1) for v in p[n]["WSN_T_ISBA"][-1]] for n in ("SIN_TRANSPORTE", "OESTE")},
            "balance_kg_m2": balance(west["WSN_T_ISBA"], still["WSN_T_ISBA"], west["QT_TOT_ISBA"], west["LES_ISBA"], still["LES_ISBA"]),
            "max_difference_west_north_mm": difference(west["WSN_T_ISBA"], p["NORTE"]["WSN_T_ISBA"]),
            "max_difference_1_2_processes_mm": difference(runs["NORTE"]["WSN_T_ISBA"], runs["NORTE_2_PROCESOS"]["WSN_T_ISBA"])}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--surfex", type=Path, required=True, help="carpeta SURFEX compilada con MPI")
    p.add_argument("--suffix", required=True, help="p. ej. LXgfortran-SFX-V8-1-1-MPIAUTO-NOOMP-O2-X0")
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    with ThreadPoolExecutor(2) as pool:
        runs = dict(zip(CASES, pool.map(lambda n: run(a.surfex, a.suffix, n, a.work), CASES)))
    doc = {"schema": "nivo-snowpappus-malla/1", "source_sha256": SOURCE_SHA256, "suffix": a.suffix, "validated": False, "artificial_weather": True,
           **report(runs), "attribution": "SURFEX/SnowPappus v1.0, DOI 10.5281/zenodo.7687821, CC BY 4.0 (código CeCILL-C)"}
    a.out.write_text(json.dumps(doc, indent=1, ensure_ascii=False)+"\n", encoding="utf-8")
    print(json.dumps(doc, ensure_ascii=False))


if __name__ == "__main__":
    main()
