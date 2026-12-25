"""Datos para decidir cómo llevar la cota de nieve al mapa. Se ejecuta a mano: no es una fuente del motor ni se programa.

- Open-Meteo, API histórica de pronósticos: columna de ARPEGE Europe (la que ya usa `src_profile_om`) en una malla de 0,1°
  y con `elevation=nan`, que devuelve la superficie real del modelo. Unas 480 unidades de cuota por 28 días.
- Meteocat XEMA: temperatura y humedad horarias de las estaciones de más de 600 m.

Un error HTTP (429 incluido) corta sin reintentar; un corte de red se reintenta una sola vez. Las respuestas no se
versionan: el estudio guarda su SHA-256.
"""
import argparse
import gzip
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PAST = "https://historical-forecast-api.open-meteo.com/v1/forecast"
XEMA = "https://analisi.transparenciacatalunya.cat/resource/"
MODEL = "meteofrance_arpege_europe"
LEVELS = (925, 850, 700, 600, 500)                       # las del motor
GRID = [(round(42.2 + .1 * i, 1), round(.5 + .1 * j, 1)) for i in range(7) for j in range(18)]
BATCH = 21


def variables():
    return ["temperature_2m", "dew_point_2m", "surface_pressure", "precipitation"] + [
        f"{v}_{p}hPa" for p in LEVELS for v in ("temperature", "relative_humidity", "geopotential_height")]


def column_url(points, first, last):
    query = {"latitude": ",".join(str(a) for a, _ in points), "longitude": ",".join(str(b) for _, b in points),
             "elevation": ",".join(["nan"] * len(points)), "hourly": ",".join(variables()), "models": MODEL, "timezone": "UTC",
             "start_date": first, "end_date": last}
    return PAST + "?" + urllib.parse.urlencode(query, safe=",")


def fetch(address):
    for last in (False, True):
        try:
            with urllib.request.urlopen(address, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError:
            raise
        except OSError:
            if last:
                raise
            time.sleep(20)


def xema(first, last):
    stations = {}
    for r in fetch(XEMA + "yqwd-vj5e.json?$limit=400"):
        lat, lon, alt = float(r["latitud"]), float(r["longitud"]), float(r["altitud"])
        if not r.get("data_baixa") and lat >= 42.2 and .5 <= lon <= 2.3 and alt >= 600:
            stations[r["codi_estacio"]] = [r["nom_estacio"], lat, lon, alt]
    codes, readings = ",".join(f"'{c}'" for c in stations), []
    for code, name in (("32", "T"), ("33", "HR")):
        where = (f"codi_estacio in({codes}) AND codi_variable='{code}' AND data_lectura>='{first}T00:00:00' AND "
                 f"data_lectura<='{last}T23:59:59' AND date_extract_mm(data_lectura)=0")
        rows = fetch(XEMA + "nzvn-apee.json?" + urllib.parse.urlencode({
            "$select": "codi_estacio,data_lectura,valor_lectura", "$where": where, "$order": "data_lectura", "$limit": "50000"}))
        if len(rows) >= 50000:
            raise SystemExit("respuesta de Meteocat cortada: pide menos días")
        readings += [[r["codi_estacio"], r["data_lectura"][:16], name, float(r["valor_lectura"])] for r in rows]
    return {"estaciones": stations, "lecturas": readings}


def main(first, last, out):
    columns = []
    for start in range(0, len(GRID), BATCH):
        points = GRID[start:start + BATCH]
        rows = fetch(column_url(points, first, last))
        if not isinstance(rows, list) or len(rows) != len(points):
            raise SystemExit("número de columnas inesperado")
        columns += [{"nodo": p, "superficie_m": r["elevation"], "hourly": r["hourly"]} for p, r in zip(points, rows)]
        time.sleep(8)
    data = {"modelo": MODEL, "desde": first, "hasta": last, "columnas": columns, "xema": xema(first, last)}
    out.write_bytes(gzip.compress(json.dumps(data, separators=(",", ":")).encode(), mtime=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("desde")
    parser.add_argument("hasta")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    main(args.desde, args.hasta, args.out)
