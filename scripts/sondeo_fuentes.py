#!/usr/bin/env python3
"""Sondeo reproducible de dos afirmaciones de disponibilidad (deja evidencia fechada en vez de una nota a mano).

    python3 scripts/sondeo_fuentes.py docs/datos/sondeos/

1. Niveles de presión que Open-Meteo sirve con datos para cada ensemble (IFS ENS, AIFS ENS, GEFS, GEM, MOGREPS):
   cuántos miembros y cuántos valores no nulos devuelve cada variable en 24 h en Pas de la Casa.
2. Inforoute 66: respuesta del servicio interno del mapa a las capas que declara su página.
Escribe `sondeo-AAAAMMDD.json` con la hora UTC, las URL y las respuestas resumidas. Un error de red se guarda
como tal (UNKNOWN), no como «no disponible».
"""
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

MODELOS = ("ecmwf_ifs025_ensemble", "ecmwf_aifs025_ensemble", "ncep_gefs_seamless", "gem_global_ensemble",
           "ukmo_global_ensemble_20km")
NIVELES = (1000, 925, 850, 800, 750, 700, 600)
CAPAS_I66 = ("layer-repere_closed", "layer-repere_danger", "layer-repere_cols", "layer-barreau_route")
UA = {"User-Agent": "meteoportinatx-sondeo/1.0 (investigación personal)"}


def leer(url, timeout=60):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def niveles(modelo):
    vs = [f"{v}_{n}hPa" for n in NIVELES for v in ("temperature", "relative_humidity", "geopotential_height")]
    q = {"latitude": 42.54, "longitude": 1.73, "elevation": "nan", "models": modelo, "hourly": ",".join(vs),
         "forecast_days": 1}
    url = "https://ensemble-api.open-meteo.com/v1/ensemble?" + urllib.parse.urlencode(q)
    try:
        d = json.loads(leer(url))
    except Exception as e:  # noqa: BLE001
        return {"estado": "UNKNOWN", "motivo": type(e).__name__}
    if d.get("error"):
        return {"estado": "UNKNOWN", "motivo": str(d.get("reason"))[:120]}
    h = d.get("hourly", {})
    miembros, valores = Counter(), Counter()
    for k, s in h.items():
        if k == "time":
            continue
        b = k.split("_member")[0]
        miembros[b] += 1
        valores[b] += sum(x is not None for x in s)
    return {"estado": "OK", "superficie_modelo_m": d.get("elevation"),
            "niveles_con_datos": sorted({int(b.rsplit("_", 1)[1][:-3]) for b in valores if valores[b] > 0}),
            "variables": {b: {"miembros": miembros[b], "valores_no_nulos": valores[b]} for b in sorted(miembros)}}


def inforoute():
    out = {}
    for capa in CAPAS_I66:
        url = ("https://www.inforoute66.fr/mod_turbolead/mod/inforoute/index.php?"
               + urllib.parse.urlencode({"action": 367, "layer": capa}))
        try:
            out[capa] = leer(url, 30).decode("utf-8", "replace")[:200]
        except urllib.error.HTTPError as e:                 # el servicio responde con un código de error y un cuerpo
            out[capa] = f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:160]}"
        except Exception as e:  # noqa: BLE001
            out[capa] = f"UNKNOWN ({type(e).__name__})"
    return out


def main(argv=None):
    dest = Path((argv or sys.argv[1:] or ["docs/datos/sondeos"])[0])
    dest.mkdir(parents=True, exist_ok=True)
    ahora = datetime.now(timezone.utc)
    doc = {"sondeo_utc": ahora.isoformat(timespec="minutes"),
           "niveles_presion": {m: niveles(m) for m in MODELOS}, "inforoute66": inforoute(),
           "nota": "evidencia de disponibilidad en ese momento; puede cambiar sin aviso"}
    f = dest / f"sondeo-{ahora:%Y%m%d}.json"
    f.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f, {m: v.get("niveles_con_datos", v.get("estado")) for m, v in doc["niveles_presion"].items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
