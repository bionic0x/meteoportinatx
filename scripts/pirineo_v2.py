"""Enriquecimiento opcional de Pages. Nunca cambia el consenso, el ledger ni los avisos."""
import json
import sys
import time
from pathlib import Path

import atmos_fields as af
import pirineo

MODELS = ("gfs_global", "gem_global")


def fetch(url):
    """Un segundo intento ante cortes de red. El cliente común respeta 429 sin reintentar."""
    return pirineo.pd.get_json(url, timeout=20, retries=1)


def compare(pois, model, get=fetch):
    """Una petición por proveedor, a la misma altitud de las series del motor."""
    variables = ("temperature_2m", "snowfall", "wind_gusts_10m")
    coords = [(p["lat"], p["lon"]) for p in pois]
    elevations = [p["alt_dem"] if p.get("alt_dem") is not None else p["alt_ref"] for p in pois]
    rows = af.fetch_points(coords, variables, model, 72, get=get, sleep=lambda _: None,
                           elevation=elevations)
    series = {}
    for p, r in zip(pois, rows):
        h = r["hourly"]
        series[p["id"]] = {"time": h["time"], "m": {model: {v: h.get(v) for v in variables}}}
    return pirineo.compact_series(series)


def build(api):
    core = json.loads((api / "core.json").read_text())
    out = {"issued": core["issued"], "extra": {}, "schema": "pirineo-v2/1"}

    def save():
        (api / "espacio.json").write_text(json.dumps(out, allow_nan=False, separators=(",", ":")))

    for model in MODELS:
        try:
            time.sleep(3)
            out["extra"][model] = compare(core["pois"], model)
            save()
        except Exception as exc:
            print(f"::warning::{model} sin datos ({type(exc).__name__})")
    try:
        # Rejilla más ligera para Pages. Mismo método y perfiles que en el laboratorio.
        out["fields"] = af.run(hours=48, meso_step=0.08, get=fetch)
    except Exception as exc:
        print(f"::warning::Campos ICON-EU sin datos ({type(exc).__name__})")
    save()


if __name__ == "__main__":
    build(Path(sys.argv[1]))
