"""Enriquecimiento opcional de Pages. Nunca cambia el consenso, el ledger ni los avisos."""
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import atmos_fields as af
import pirineo

MODELS = ("gfs_global", "gem_global")


def fetch(url):
    """Un segundo intento ante cortes de red. El cliente común respeta 429 sin reintentar."""
    return pirineo.pd.get_json(url, timeout=20, retries=1)


def compare(pois, model, get=fetch, start=None):
    """Una petición por proveedor, a la misma altitud de las series del motor."""
    variables = ("temperature_2m", "snowfall", "wind_gusts_10m")
    coords = [(p["lat"], p["lon"]) for p in pois]
    elevations = [p["alt_dem"] if p.get("alt_dem") is not None else p["alt_ref"] for p in pois]
    rows = af.fetch_points(coords, variables, model, 72, get=get, sleep=lambda _: None,
                           elevation=elevations, start=start)
    series = {}
    for p, r in zip(pois, rows):
        h = r["hourly"]
        series[p["id"]] = {"time": h["time"], "m": {model: {v: h.get(v) for v in variables}}}
    return pirineo.compact_series(series)


def stage_route_backup(api, rows, lats, lons, start):
    """Solo en Pages y solo sin AROME. No interpolar ni mezclar mallas o ciclos."""
    target = api / "grid.json"
    if json.loads(target.read_text()).get("fields"):
        return False
    grid = pirineo.route_grid(rows, lats, lons, "icon_eu")
    if grid["time"][0] != start.strftime("%Y-%m-%dT%H:%M"):
        raise ValueError("ICON-EU fuera del ciclo de puntos")
    grid["respaldo"] = True
    tmp = target.with_suffix(".json.part")
    tmp.write_text(json.dumps(grid, allow_nan=False, separators=(",", ":")))
    tmp.replace(target)
    return True


def build(api):
    core = json.loads((api / "core.json").read_text())
    out = {"issued": core["issued"], "extra": {}, "schema": "pirineo-v2/1"}

    series = json.loads((api / "series.json").read_text())
    first = next((p["time"][0] for p in series.values() if p.get("time")), None)
    if not first:
        print("::warning::Sin eje temporal de puntos para el explorador")
        return
    start = datetime.strptime(first, "%Y-%m-%dT%H:%M")

    def save(fields=None):
        if fields is not None:
            out["fields"] = fields
        # Un corte de red o del proceso conserva el último documento completo.
        tmp = api / "espacio.json.part"
        tmp.write_text(json.dumps(out, allow_nan=False, separators=(",", ":")))
        tmp.replace(api / "espacio.json")

    def report(name, exc):
        cause = exc.__context__ or exc
        reason = "HTTP " + str(cause.code) if hasattr(cause, "code") else type(cause).__name__
        print(f"::warning::{name} sin datos ({reason})", flush=True)

    def publish(fields):
        save(fields)
        layers = [k for k in ("perfiles", "meso", "sinoptica") if k in fields]
        print(f"::notice::ICON-EU capas guardadas {', '.join(layers)} desde {first} UTC", flush=True)

    def backup(rows, lats, lons):
        try:
            if stage_route_backup(api, rows, lats, lons, start):
                print("::notice::Rutas con la malla horaria de respaldo ICON-EU", flush=True)
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            report("Respaldo de rutas", exc)

    af.run(hours=48, meso_step=0.08, get=fetch, start=start, on_block=publish, on_error=report, on_surface=backup)
    for model in MODELS:
        try:
            time.sleep(3)
            points = compare(core["pois"], model, start=start)
            available = sum(bool(p["m"][model]) for p in points.values())
            if not available:
                raise ValueError("Sin series utilizables")
            out["extra"][model] = points
            save()
            print(f"::notice::{model} con datos en {available}/{len(points)} puntos", flush=True)
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError) as exc:
            report(model, exc)
    save()


if __name__ == "__main__":
    build(Path(sys.argv[1]))
