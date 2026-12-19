"""RC4 cold-pool shadow candidate; pure, offline, not calibrated."""
from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timedelta

from geo05_microclima import enfriamiento_micro, sol_bajo
from alp_microclimate import wet_bulb_psychro

SCHEMA = "alp-rc4-cold-pool-shadow/1"
# Prespecified from the existing GEO-05 sensitivity family, not fitted to XEMA.
COEFFICIENTS = {"cold_pool": 1.0, "cold_pool_strong_sensitivity": 2.0}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def finite(x):
    return type(x) in (float, int) and math.isfinite(x)


def utc(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.utcoffset() != timedelta(0):
        raise ValueError("UTC timestamps required")
    return t


def endpoint(row, lat, lon, tpi_m):
    """Apply the existing conditional cooling kernel only on admissible inputs."""
    t = row.get("vertical_t_c")
    wind = row.get("forecast_asset_wind_ms")
    if row.get("vertical_state") != "VALID" or not finite(t) or not -100 < t < 60:
        return None
    if not finite(tpi_m) or not finite(wind) or not 0 <= wind <= 120:
        return None
    at = utc(row["valid_utc"])
    night = sol_bajo(lat, lon, at.isoformat())
    out = {}
    for name, coefficient in COEFFICIENTS.items():
        adjusted = t - enfriamiento_micro(coefficient, tpi_m, wind, night)
        if not -100 < adjusted < 60:
            return None
        td, p = row.get("vertical_td_c"), row.get("vertical_p_hpa")
        tw = None
        if finite(td) and finite(p) and -110 < td <= t + .1 and 200 < p <= 1100:
            tw = wet_bulb_psychro(adjusted, min(adjusted, td), p)
            if not finite(tw):
                tw = None
        out[name] = {"temperature_c": adjusted, "wet_bulb_c": tw}
    return out


def freeze(period):
    """Produce prospective candidates; caller must independently verify publication and source hashes."""
    required = {"schema", "model", "station", "cycle_utc", "captured_utc",
                "lat", "lon", "tpi_m", "source_sha256", "terrain_sha256",
                "wind_source_sha256", "endpoints"}
    if set(period) != required or period["schema"] != "alp-rc4-cold-pool-input/1":
        raise ValueError("unexpected forecast-only input contract")
    for key in ("source_sha256", "terrain_sha256", "wind_source_sha256"):
        if not isinstance(period[key], str) or not re.fullmatch(r"[a-f0-9]{64}", period[key]):
            raise ValueError("missing provenance digest")
    if not all(isinstance(period[k], str) and period[k] for k in ("model", "station")):
        raise ValueError("missing forecast identity")
    lat, lon = period["lat"], period["lon"]
    if not finite(lat) or not finite(lon) or not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError("invalid station coordinates")
    cycle, capture = map(utc, (period["cycle_utc"], period["captured_utc"]))
    if not cycle <= capture <= cycle + timedelta(hours=36):
        raise ValueError("invalid capture chronology")
    rows = period["endpoints"]
    keys = {"valid_utc", "raw_t_c", "fixed_t_c", "vertical_t_c", "vertical_state",
            "vertical_td_c", "vertical_p_hpa", "forecast_asset_wind_ms"}
    if not isinstance(rows, list) or len(rows) != 2 or any(set(row) != keys for row in rows):
        raise ValueError("exactly two forecast-only endpoints required")
    a, b = [utc(row["valid_utc"]) for row in rows]
    if not capture < a or b-a != timedelta(hours=1):
        raise ValueError("forecast not prospective or non-hourly")
    source = {"input_sha256": sha(period), "config_sha256": sha(COEFFICIENTS),
              "model": period["model"], "station": period["station"],
              "cycle_utc": cycle.isoformat(), "captured_utc": capture.isoformat(),
              "valid_from": a.isoformat(), "valid_to": b.isoformat()}
    out = {"schema": SCHEMA, **source, "state": "UNKNOWN",
           "temperature_variants": None, "wet_bulb_sensitivity": None,
           "coefficients": dict(COEFFICIENTS), "operational": False,
           "skill_verified": False, "publication_attested": False}
    if not all(finite(row[k]) and -100 < row[k] < 60
               for row in rows for k in ("raw_t_c", "fixed_t_c", "vertical_t_c")):
        return out
    endpoints = [endpoint(row, lat, lon, period["tpi_m"]) for row in rows]
    if any(v is None for v in endpoints):
        return out
    out["state"] = "SHADOW_CANDIDATE"
    out["temperature_variants"] = {
        **{v: sum(row[k] for row in rows)/2
           for v, k in (("raw", "raw_t_c"), ("fixed", "fixed_t_c"), ("vertical", "vertical_t_c"))},
        **{k: sum(v[k]["temperature_c"] for v in endpoints)/2 for k in COEFFICIENTS}}
    if all(finite(v[k]["wet_bulb_c"]) for v in endpoints for k in COEFFICIENTS):
        out["wet_bulb_sensitivity"] = {
            k: sum(v[k]["wet_bulb_c"] for v in endpoints)/2 for k in COEFFICIENTS}
    return out
