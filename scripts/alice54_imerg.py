"""ALICE-54: lluvia IMERG Early de tres celdas (24-09 a 14-10-2025) y contraste con ERA5-Land y la estación B908X.

Sin `--execute` no usa la red. Los huecos quedan como None: nunca se rellenan con cero ni se interpolan.
Investigación experimental: no valida ningún producto ni sirve como forzamiento hidrológico certificado.
"""
import argparse
import datetime as dt
import json
import math
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SERVICIO = "https://gis.earthdata.nasa.gov/portal/rest/services/GESDISC/GPM_3IMERGHHE/ImageServer"
# Centros de celda de 0,1 grados. B908X está en 1,4925 E, 39,056 N: su celda es la del oeste.
CELDAS = {"sur": (1.55, 39.05), "norte": (1.55, 39.15), "oeste": (1.45, 39.05)}
PESOS_CUENCA = {"sur": 0.5432545125591828, "norte": 0.4567454874408208}   # ALICE-48
UTC = dt.timezone.utc
INICIO = dt.datetime(2025, 9, 24, tzinfo=UTC)
DIAS = 21
PASO_MS = 1_800_000
BLOQUE = 12                     # el servicio mezcla como mucho 20 imágenes


def ranuras():
    a = int(INICIO.timestamp() * 1000)
    return [a + i * PASO_MS for i in range(48 * DIAS)]


def leer_muestras(doc, celda, esperadas):
    """Valida una respuesta de getSamples y devuelve {ms: mm/h}. Lanza ValueError si algo no cuadra."""
    if "error" in doc or not isinstance(doc.get("samples"), list):
        raise ValueError("respuesta de error o sin muestras")
    x, y = CELDAS[celda]
    r = {}
    for s in doc["samples"]:
        a, p, v = s["attributes"], s["location"], float(s["value"])
        t = int(a["stdtime"])
        if t not in esperadas or t in r:
            raise ValueError("instante inesperado o repetido")
        if a["variable"] != "precipitation" or float(a["precipitation"]) != v:
            raise ValueError("la variable o el valor no coinciden")
        if abs(p["x"] - x) > 1e-7 or abs(p["y"] - y) > 1e-7 or abs(float(s["resolution"]) - 0.1) > 1e-7:
            raise ValueError("celda distinta de la pedida")
        if not math.isfinite(v) or v < 0:
            raise ValueError("lluvia no válida")
        r[t] = v
    return r


def horario(medias):
    """Lista de 48·DIAS intensidades (mm/h) a mm por hora; None si falta alguna de las dos mitades."""
    if len(medias) % 2:
        raise ValueError("número impar de intervalos")
    return [None if a is None or b is None else (a + b) / 2 for a, b in zip(medias[::2], medias[1::2])]


def suma(v):
    """(mm, horas válidas, horas totales): la suma es un mínimo si faltan horas."""
    ok = [x for x in v if x is not None]
    return round(sum(ok), 1), len(ok), len(v)


def correlacion(a, b):
    p = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    if len(p) < 3:
        return None
    mx, my = (sum(c) / len(p) for c in zip(*p))
    sxy = sum((x - mx) * (y - my) for x, y in p)
    sx, sy = (math.sqrt(sum((q[i] - m) ** 2 for q in p)) for i, m in ((0, mx), (1, my)))
    return round(sxy / (sx * sy), 3) if sx and sy else None


def descargar(destino):
    destino.mkdir(parents=True, exist_ok=True)
    s = ranuras()

    def uno(a):
        i, celda = a
        t = s[i:i + BLOQUE]
        f = destino / f"{celda}_{t[0]}.json"
        q = {"geometry": "{},{}".format(*CELDAS[celda]), "geometryType": "esriGeometryPoint",
             "time": f"{t[0]},{t[-1]}", "returnFirstValueOnly": "false", "interpolation": "RSP_NearestNeighbor",
             "outFields": "stdtime,variable,precipitation", "f": "pjson"}
        for k in range(3):
            if f.exists():
                break
            try:
                with urllib.request.urlopen(f"{SERVICIO}/getSamples?{urllib.parse.urlencode(q)}", timeout=45) as r:
                    b = r.read(8_000_000)
                leer_muestras(json.loads(b), celda, set(t))
                f.write_bytes(b)
            except (OSError, ValueError):
                time.sleep(1 + k)

    with ThreadPoolExecutor(6) as ex:
        list(ex.map(uno, [(i, c) for i in range(0, len(s), BLOQUE) for c in CELDAS]))


def montar(origen):
    """Series de mm/h por celda a partir de las respuestas guardadas; None donde no hay dato."""
    s = ranuras()
    r = {}
    for c in CELDAS:
        v = {}
        for i in range(0, len(s), BLOQUE):
            f = origen / f"{c}_{s[i]}.json"
            if f.exists():
                v.update(leer_muestras(json.loads(f.read_bytes()), c, set(s[i:i + BLOQUE])))
        r[c] = [v.get(t) for t in s]
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--datos", type=Path, required=True, help="carpeta de las respuestas originales")
    p.add_argument("--execute", action="store_true", help="descarga lo que falte (usa la red)")
    a = p.parse_args()
    if a.execute:
        descargar(a.datos)
    r = montar(a.datos)
    print(json.dumps({"producto": "IMERG Early V07, servicio GIS de NASA GES DISC", "unidad": "mm/h",
                      "inicio_utc": INICIO.isoformat(), "paso_min": 30, "celdas": CELDAS, "intensidad": r},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
