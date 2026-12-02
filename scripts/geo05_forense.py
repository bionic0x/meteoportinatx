#!/usr/bin/env python3
"""GEO-05 E5: reconstrucción forense de la campaña de innivación del 23-nov al 1-dic de 2026.

    python scripts/geo05_forense.py --out-dir docs/datos/innivacion/forense-nov2026

Separa siempre la naturaleza de cada evidencia (nunca se mezclan en una cifra):
- **pronostico_congelado**: Open-Meteo Previous Runs (`*_previous_day1`, `*_previous_day3`): lo que los modelos
  decían 1 y 3 días antes. Es la única referencia válida para juzgar una previsión sin sesgo de anticipación.
- **reconstruccion_retrospectiva**: Open-Meteo Previous Runs sin sufijo (primeras horas de cada ciclo
  encadenadas). Describe lo que probablemente ocurrió; **no** sustituye a la previsión histórica.
- **observacion_instrumental**: XEMA (Meteocat, datos abiertos): T (var. 32) y HR (var. 33) semihorarias.
- operativa declarada, testimonial, webcams y previsiones archivadas en el proyecto: `evidencias.csv`,
  registradas a mano con su fuente y su clase; lo que no se ha encontrado queda UNKNOWN o PENDIENTE.

Limitación declarada: Previous Runs no sirve niveles de presión, así que la Tw se calcula en cada cota con la
reducción de Open-Meteo (gradiente fijo): no ve inversiones. Las cotas de análisis (1.700/2.000/2.300 m) son
niveles de estudio, no afirmaciones sobre dónde hay cañones.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from weather_core import pressure_hpa_at, wet_bulb_psychro  # noqa: E402

INICIO, FIN = "2026-11-23", "2026-12-01"
MODELOS = ["ecmwf_ifs025", "icon_seamless", "meteofrance_seamless", "gfs_seamless"]
COTAS = [1700, 2000, 2300]
UMBRALES = [-2.0, -4.0]
# Centroides de los límites OSM de E2 (docs/datos/innivacion/osm/*.geojson), no coordenadas inventadas.
ESTACIONES = {"masella": (42.3440, 1.9013), "la-molina": (42.3269, 1.9420), "grandvalira": (42.5454, 1.6766),
              "ordino-arcalis": (42.6283, 1.4879), "pal-arinsal": (42.5493, 1.4650), "font-romeu": (42.5315, 2.0292),
              "les-angles": (42.5714, 2.0564), "formigueres": (42.6245, 2.0515), "porte-puymorens": (42.5493, 1.7943)}
XEMA = {"ZD": ("Tosa d'Alp", 2478), "Z3": ("Malniu", 2230), "Z9": ("Cadí Nord", 2143), "DP": ("Das", 1097),
        "YA": ("Puigcerdà", 1150)}
FUENTES = {"": "reconstruccion_retrospectiva", "_previous_day1": "pronostico_congelado_D-1",
           "_previous_day3": "pronostico_congelado_D-3"}


def noche_de(iso):
    """Noche 17–09 UTC a la que pertenece una hora; None fuera de ese tramo. La noche lleva la fecha de su tarde."""
    dt = datetime.fromisoformat(iso)
    if dt.hour >= 17:
        return dt.date().isoformat()
    if dt.hour < 9:
        return (dt.date() - timedelta(days=1)).isoformat()
    return None


def horas_bajo_umbral(series, umbrales=UMBRALES):
    """{noche: {umbral: horas, 'n': horas con dato, 'UNKNOWN': horas sin dato}} a partir de [(iso, tw)]."""
    out = defaultdict(lambda: {**{u: 0 for u in umbrales}, "n": 0, "UNKNOWN": 0})
    for iso, tw in series:
        n = noche_de(iso)
        if n is None:
            continue
        if tw is None:
            out[n]["UNKNOWN"] += 1
            continue
        out[n]["n"] += 1
        for u in umbrales:
            if tw <= u:
                out[n][u] += 1
    return dict(out)


def estado_noche(n_con_dato, total=16, minimo=12):
    """OK solo con ≥ 12 de 16 horas con dato; si no, PARCIAL (VI-D5, D5-03) o UNKNOWN sin ninguna."""
    if n_con_dato == 0:
        return "UNKNOWN"
    return "OK" if n_con_dato >= minimo else "PARCIAL"


def tw_desde_hr(t, hr, z):
    if t is None or hr is None or hr <= 0:
        return None
    g = math.log(min(hr, 100.0) / 100.0) + 17.62 * t / (243.12 + t)
    td = 243.12 * g / (17.62 - g)
    return wet_bulb_psychro(t, td, pressure_hpa_at(z))


def _get(url, opener=urllib.request.urlopen):
    for i in range(4):
        try:
            with opener(url, timeout=90) as r:
                return json.loads(r.read())
        except Exception:  # noqa: BLE001 - red: reintento; si falla, la fuente queda UNKNOWN
            time.sleep(5 * (i + 1))
    return None


def previous_runs(modelo):
    locs = [(e, la, lo, z) for e, (la, lo) in ESTACIONES.items() for z in COTAS]
    vars_ = [f"{v}{s}" for s in FUENTES for v in ("temperature_2m", "dew_point_2m")]
    q = {"latitude": ",".join(f"{la}" for _, la, _, _ in locs), "longitude": ",".join(f"{lo}" for _, _, lo, _ in locs),
         "elevation": ",".join(str(z) for *_, z in locs), "hourly": ",".join(vars_), "models": modelo,
         "start_date": INICIO, "end_date": (datetime.fromisoformat(FIN) + timedelta(days=1)).date().isoformat(),
         "timezone": "GMT"}
    d = _get("https://previous-runs-api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q))
    if d is None:
        return None
    d = d if isinstance(d, list) else [d]
    return [(loc, x) for loc, x in zip(locs, d)]


def xema(codi):
    w = (f"codi_estacio='{codi}' AND (codi_variable='32' OR codi_variable='33') AND data_lectura>='{INICIO}T00:00:00'"
         f" AND data_lectura<'{(datetime.fromisoformat(FIN) + timedelta(days=1)).date().isoformat()}T12:00:00'")
    url = "https://analisi.transparenciacatalunya.cat/resource/nzvn-apee.json?" + urllib.parse.urlencode(
        {"$where": w, "$limit": 10000})
    rows = _get(url)
    if rows is None:
        return None
    by = defaultdict(dict)
    for r in rows:
        iso = r["data_lectura"][:13] + ":00"  # agrega a la hora: se queda la última lectura válida
        by[iso][r["codi_variable"]] = float(r["valor_lectura"])
    return sorted((iso, v.get("32"), v.get("33")) for iso, v in by.items())


def main(argv=None):  # pragma: no cover - red
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out-dir", default=str(ROOT / "docs/datos/innivacion/forense-nov2026"))
    a = ap.parse_args(argv)
    od = Path(a.out_dir)
    od.mkdir(parents=True, exist_ok=True)
    filas = []
    for m in MODELOS:
        res = previous_runs(m)
        if res is None:
            filas.append({"estacion": "*", "cota": "*", "fuente": "*", "modelo": m, "noche": "*", "estado": "UNKNOWN"})
            continue
        for (est, _, _, z), d in res:
            h = d["hourly"]
            for suf, fuente in FUENTES.items():
                serie = [(iso, wet_bulb_psychro(t, td, pressure_hpa_at(z)) if None not in (t, td) else None)
                         for iso, t, td in zip(h["time"], h[f"temperature_2m{suf}"], h[f"dew_point_2m{suf}"])]
                for noche, c in sorted(horas_bajo_umbral(serie).items()):
                    if not (INICIO <= noche <= FIN):
                        continue
                    filas.append({"estacion": est, "cota": z, "fuente": fuente, "modelo": m, "noche": noche,
                                  "estado": estado_noche(c["n"]), "h_tw_le_-2": c[-2.0], "h_tw_le_-4": c[-4.0],
                                  "h_con_dato": c["n"], "h_sin_dato": c["UNKNOWN"]})
    campos = ["estacion", "cota", "fuente", "modelo", "noche", "estado", "h_tw_le_-2", "h_tw_le_-4", "h_con_dato", "h_sin_dato"]
    with (od / "noches-modelos.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, campos)
        w.writeheader()
        w.writerows(filas)
    obs = []
    for codi, (nombre, z) in XEMA.items():
        serie = xema(codi)
        if serie is None:
            obs.append({"codi": codi, "estacion": nombre, "z": z, "noche": "*", "estado": "UNKNOWN"})
            continue
        tw = [(iso, tw_desde_hr(t, hr, z)) for iso, t, hr in serie]
        for noche, c in sorted(horas_bajo_umbral(tw).items()):
            if INICIO <= noche <= FIN:
                tmin = min((t for iso, t, _ in serie if noche_de(iso) == noche and t is not None), default=None)
                obs.append({"codi": codi, "estacion": nombre, "z": z, "noche": noche, "estado": estado_noche(c["n"]),
                            "h_tw_le_-2": c[-2.0], "h_tw_le_-4": c[-4.0], "h_con_dato": c["n"], "tmin": tmin})
    with (od / "noches-xema.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["codi", "estacion", "z", "noche", "estado", "h_tw_le_-2", "h_tw_le_-4", "h_con_dato", "tmin"])
        w.writeheader()
        w.writerows(obs)
    print(len(filas), "filas de modelos;", len(obs), "filas XEMA")
    return 0


if __name__ == "__main__":
    sys.exit(main())
