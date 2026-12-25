"""ALICE-54: series IMERG Late y huecos de IMERG Early a partir de recortes HDF5/NetCDF de NASA Harmony.

Lee recortes ya descargados (tres celdas, 24-09 a 14-10-2025); no usa la red. Un intervalo ausente queda como None.
"""
import argparse
import datetime as dt
import json
import re
from pathlib import Path

try:
    from alice54_imerg import CELDAS, INICIO, ranuras
except ImportError:  # importado como paquete
    from scripts.alice54_imerg import CELDAS, INICIO, ranuras

VARIABLES = ("precipitation", "precipitationQualityIndex", "Intermediate/MWprecipitation")


def instante(nombre):
    """(producto, ms desde 1970) a partir del nombre oficial del archivo."""
    m = re.search(r"3B-HHR-([EL])\.MS\.MRG\.3IMERG\.(\d{8})-S(\d{6})", nombre)
    if not m:
        raise ValueError("nombre de archivo IMERG no reconocido")
    t = dt.datetime.strptime(m[2] + m[3], "%Y%m%d%H%M%S").replace(tzinfo=dt.timezone.utc)
    return m[1], int(t.timestamp() * 1000)


def leer(carpeta):
    """{'E'|'L': {variable: {celda: [1008 valores o None]}}}"""
    import netCDF4
    import numpy as np

    pos = {t: i for i, t in enumerate(ranuras())}
    r = {p: {v: {c: [None] * len(pos) for c in CELDAS} for v in VARIABLES} for p in "EL"}
    for f in sorted(carpeta.glob("*.nc4")):
        prod, t = instante(f.name)
        with netCDF4.Dataset(f) as d:
            g = d["Grid"]
            ini = dt.datetime(1980, 1, 6, tzinfo=dt.timezone.utc) + dt.timedelta(seconds=int(g["time_bnds"][0][0]))
            if int(ini.timestamp() * 1000) != t:
                raise ValueError(f"{f.name}: el intervalo no empieza donde dice el nombre")
            for c, (x, y) in CELDAS.items():
                i = int(np.argmin(abs(g["lon"][:] - x)))
                j = int(np.argmin(abs(g["lat"][:] - y)))
                if abs(g["lon"][i] - x) > 1e-3 or abs(g["lat"][j] - y) > 1e-3:
                    raise ValueError(f"{f.name}: falta la celda {c}")
                for v in VARIABLES:
                    q = g[v][0, i, j]
                    if not np.ma.is_masked(q) and q >= 0:
                        r[prod][v][c][pos[t]] = round(float(q), 4)
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--datos", type=Path, required=True)
    r = leer(p.parse_args().datos)
    huecos = {c: [i for i, x in enumerate(r["E"]["precipitation"][c]) if x is not None] for c in CELDAS}
    print(json.dumps({
        "producto": "IMERG Late V07B, recortes nativos de NASA Harmony", "unidad": "mm/h",
        "inicio_utc": INICIO.isoformat(), "paso_min": 30, "celdas": CELDAS,
        "intensidad": r["L"]["precipitation"], "indice_calidad": r["L"]["precipitationQualityIndex"],
        "microondas_mm_h": r["L"]["Intermediate/MWprecipitation"],
        "early_intervalos_recuperados": {c: {str(i): r["E"]["precipitation"][c][i] for i in v}
                                         for c, v in huecos.items()}}, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
