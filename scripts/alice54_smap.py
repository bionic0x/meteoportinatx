"""ALICE-54: humedad del suelo SMAP L3 y L4 en Ibiza (24-09 a 14-10-2025) a partir de recortes de NASA Harmony.

Lee recortes ya descargados, en la rejilla original EASE-2 de 9 km; no usa la red ni reproyecta. `--urls` imprime las
peticiones, que exigen cuenta de NASA Earthdata. Investigación experimental: no es un aviso.
"""
import argparse
import datetime as dt
import json
import re
import urllib.parse
from pathlib import Path

COLECCION = {"L3": "C2938664763-NSIDC_CPRD", "L4": "C3480440870-NSIDC_CPRD"}
CAJA = (1.0, 38.5, 2.1, 39.6)
PERIODO = ("2025-09-24T00:00:00Z", "2025-10-14T23:59:59Z")
CELDA = (39.086, 1.540)         # centro de la celda de 9 km que contiene Portinatx
_L3 = ("soil_moisture", "retrieval_qual_flag", "surface_flag", "static_water_body_fraction", "tb_time_seconds",
       "latitude", "longitude")
_L4 = ("sm_surface", "sm_rootzone", "sm_rootzone_wetness", "precipitation_total_surface_flux", "overland_runoff_flux",
       "land_evapotranspiration_flux", "land_fraction_saturated")
VARIABLES = {
    "L3": [f"Soil_Moisture_Retrieval_Data_{g}/{v}{s}" for g, s in (("AM", ""), ("PM", "_pm")) for v in _L3],
    "L4": [f"Geophysical_Data/{v}" for v in _L4] + ["cell_lat", "cell_lon", "time"],
}


def url(nivel):
    """Petición Harmony sin reproyección ni relleno."""
    o, s, e, n = CAJA
    q = [("subset", f"lat({s}:{n})"), ("subset", f"lon({o}:{e})"), ("subset", 'time("{}":"{}")'.format(*PERIODO)),
         ("format", "application/netcdf"), ("forceAsync", "true"), ("skipPreview", "true"),
         ("variable", ",".join(VARIABLES[nivel]))]
    return (f"https://harmony.earthdata.nasa.gov/{COLECCION[nivel]}/ogc-api-coverages/1.0.0/collections/"
            f"parameter_vars/coverage/rangeset?{urllib.parse.urlencode(q)}")


def retenido_mm(antes, despues, vispera, espesor_mm=1000):
    """(ganado, retenido en la víspera, fracción) a partir de humedades volumétricas."""
    if not antes < despues:
        raise ValueError("no hay ganancia de agua")
    g, r = (despues - antes) * espesor_mm, (vispera - antes) * espesor_mm
    return round(g, 1), round(r, 1), round(r / g, 2)


def leer_l4(carpeta):
    import netCDF4
    import numpy as np

    r = []
    for f in sorted(carpeta.glob("SMAP_L4_SM_gph_*.nc4")):
        with netCDF4.Dataset(f) as d:
            la, lo = d["cell_lat"][:], d["cell_lon"][:]
            i = np.unravel_index(np.argmin(abs(la - CELDA[0]) + abs(lo - CELDA[1])), la.shape)
            if abs(la[i] - CELDA[0]) > 0.01 or abs(lo[i] - CELDA[1]) > 0.01:
                raise ValueError("no está la celda de Portinatx")
            o = {"utc": dt.datetime.strptime(re.search(r"\d{8}T\d{6}", f.name)[0], "%Y%m%dT%H%M%S").isoformat() + "Z"}
            for v in _L4:
                x = d["Geophysical_Data"][v][i]
                flujo = v.endswith("_flux")
                o[v.replace("_flux", "_mm_3h") if flujo else v] = (
                    None if np.ma.is_masked(x) else round(float(x) * (10800 if flujo else 1), 4))
            r.append(o)
    return r


def leer_l3(carpeta):
    """Por día y pase: celdas de Ibiza observadas, con humedad, y fracción mínima de agua."""
    import netCDF4
    import numpy as np

    r = []
    for f in sorted(carpeta.glob("SMAP_L3_SM_P_E_*.nc4")):
        with netCDF4.Dataset(f) as d:
            for pase, s in (("AM", ""), ("PM", "_pm")):
                g = d["Soil_Moisture_Retrieval_Data_" + pase]
                la, lo = g["latitude" + s][:], g["longitude" + s][:]
                w = np.ma.filled((la > 38.8) & (la < 39.2) & (lo > 1.1) & (lo < 1.75), False)
                agua = np.ma.compressed(g["static_water_body_fraction" + s][:][w])
                r.append({"dia": re.search(r"E_(\d{8})", f.name)[1], "pase": pase,
                          "celdas_observadas": int(np.ma.count(g["tb_time_seconds" + s][:][w])),
                          "celdas_con_humedad": int(np.ma.count(g["soil_moisture" + s][:][w])),
                          "agua_minima": round(float(agua.min()), 2) if agua.size else None})
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--datos", type=Path)
    p.add_argument("--urls", action="store_true", help="solo imprime las peticiones")
    a = p.parse_args()
    if a.urls or a.datos is None:
        print("\n".join(f"{n}: {url(n)}" for n in COLECCION))
        return 0
    print(json.dumps({"schema": "alice54-smap/1", "operational": False, "celda_L4": CELDA,
                      "aviso": "L4 es un modelo con asimilación, no una medida local", "L3": leer_l3(a.datos),
                      "L4": leer_l4(a.datos)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
