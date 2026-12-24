"""Sonda única para decidir cómo llevar la cota de nieve al mapa. No es una fuente del motor ni se programa.

Pide a Open-Meteo la columna de ARPEGE Europe (la que ya usa `src_profile_om`) en una malla de 0,1°, con
`elevation=nan` para que devuelva la superficie real del modelo, y en los cuatro puntos del motor tal como los pide hoy.
Guarda las respuestas sin tocar. Un error HTTP (429 incluido) corta ese servidor sin reintentar; un corte de red se
reintenta una sola vez.
"""
import argparse
import gzip
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

LIVE = "https://api.open-meteo.com/v1/forecast"
PAST = "https://historical-forecast-api.open-meteo.com/v1/forecast"
MODEL = "meteofrance_arpege_europe"
LEVELS = (925, 850, 700, 600, 500)                       # las del motor
EXTRA = (950, 900, 800, 750)                             # para saber si cambian la cota
SURFACE = ("temperature_2m", "dew_point_2m", "surface_pressure", "precipitation")
ENGINE = {"norte": (42.62, 1.80), "sur": (42.40, 1.90), "aran": (42.72, 0.85), "pallars": (42.52, 0.95)}
GRID = [(round(42.2 + .1 * i, 1), round(.5 + .1 * j, 1)) for i in range(7) for j in range(18)]
BATCH = 21


def variables(levels):
    return list(SURFACE) + [f"{v}_{p}hPa" for p in levels for v in ("temperature", "relative_humidity", "geopotential_height")]


def url(base, points, levels, nan, **period):
    query = {"latitude": ",".join(f"{a}" for a, _ in points), "longitude": ",".join(f"{b}" for _, b in points),
             "hourly": ",".join(variables(levels)), "models": MODEL, "timezone": "UTC", **period}
    if nan:
        query["elevation"] = ",".join(["nan"] * len(points))
    return base + "?" + urllib.parse.urlencode(query, safe=",")


def fetch(address):
    for last in (False, True):
        try:
            with urllib.request.urlopen(address, timeout=60) as response:
                data = json.load(response)
            return data if isinstance(data, list) else [data]
        except urllib.error.HTTPError:
            raise
        except OSError:
            if last:
                raise
            time.sleep(20)


def main(out, days):
    now = datetime.now(timezone.utc)
    period = {"start_date": (now - timedelta(days=days)).strftime("%Y-%m-%d"), "end_date": (now - timedelta(days=1)).strftime("%Y-%m-%d")}
    jobs = [("motor_hoy", list(ENGINE.values()), LEVELS, False, LIVE, {"forecast_hours": 72}),
            ("motor_nan", list(ENGINE.values()), LEVELS, True, LIVE, {"forecast_hours": 72})]
    for start in range(0, len(GRID), BATCH):
        jobs.append((f"malla_{start:03d}", GRID[start:start + BATCH], LEVELS + EXTRA, True, LIVE, {"forecast_hours": 72}))
    for start in range(0, len(GRID), BATCH):
        jobs.append((f"pasado_{start:03d}", GRID[start:start + BATCH], LEVELS, True, PAST, period))
    result, weight, stopped = {}, 0.0, set()
    for name, points, levels, nan, base, extra in jobs:
        if base in stopped:
            result[name] = {"estado": "NO_PEDIDO"}
            continue
        try:
            rows = fetch(url(base, points, levels, nan, **extra))
            result[name] = {"estado": "OK" if len(rows) == len(points) else "INCOMPLETO", "puntos": points, "datos": rows}
        except (OSError, ValueError) as exc:
            code = getattr(exc, "code", None)
            reason = exc.read(300).decode("utf-8", "replace") if isinstance(exc, urllib.error.HTTPError) else type(exc).__name__
            result[name] = {"estado": "ERROR", "http": code, "motivo": reason}
            if code:
                stopped.add(base)
        # Coste según la documentación de Open-Meteo: puntos × (variables / 10) × (días / 14), con mínimo 1 en cada factor
        span = days if base == PAST else 3
        weight += len(points) * max(1, len(variables(levels)) / 10) * max(1, span / 14)
        print(name, result[name]["estado"], result[name].get("http") or "", result[name].get("motivo") or "", flush=True)
        time.sleep(8)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(gzip.compress(json.dumps({"pedido_utc": now.isoformat(), "modelo": MODEL, "coste_estimado": round(weight), "respuestas": result},
                                             separators=(",", ":")).encode(), mtime=0))
    print(json.dumps({"coste_estimado": round(weight), "bytes": out.stat().st_size, "estados": {k: v["estado"] for k, v in result.items()}}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dias", type=int, default=28)
    args = parser.parse_args()
    main(args.out, args.dias)
