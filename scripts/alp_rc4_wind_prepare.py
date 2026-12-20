"""RC4-M2 wind preparation: explicit same-payload NWP wind and GEO-05 Sx sensitivity."""
from __future__ import annotations

import hashlib
import json
import math
from datetime import timedelta

from alp_microclimate import field
from alp_rc4 import MODELS, STATIONS, utc, derive
from geo05_microclima import factor_viento

WIND_FIELDS = ("wind_speed_10m", "wind_direction_10m")


def finite(x):
    return type(x) in (float, int) and math.isfinite(x)


def wind_endpoint(row, model, i, sx):
    """No missing-sector fallback: native wind is not local wind."""
    n = len(row["hourly"]["time"])
    speed = field(row, model, WIND_FIELDS[0], i, n, ("m/s",))
    if speed is None:
        kmh = field(row, model, WIND_FIELDS[0], i, n, ("km/h",))
        speed = kmh / 3.6 if kmh is not None else None
    direction = field(row, model, WIND_FIELDS[1], i, n, ("°",))
    out = {"state": "UNKNOWN", "grid_wind_ms": speed, "wind_from_deg": direction,
           "factor": None, "estimated_asset_wind_ms": None}
    if not finite(speed) or not 0 <= speed <= 120:
        out["grid_wind_ms"] = None
        return out
    if not finite(direction) or not 0 <= direction <= 360:
        out["wind_from_deg"] = None
        return out
    if not isinstance(sx, dict):
        return out
    clean = {k: v for k, v in sx.items() if k in ("N", "NW", "W", "S")
             and finite(v) and -90 <= v <= 90}
    multiplier, flag = factor_viento(clean, direction % 360)
    if flag or not finite(multiplier):
        return out
    local = speed * multiplier
    if not 0 <= local <= 120:
        return out
    out.update(state="CONDITIONAL_SX_ESTIMATE", factor=multiplier,
               estimated_asset_wind_ms=local)
    return out


def prepare(raw, station_id, model, cycle_utc, captured_utc, expected_sha256, terrain_raw):
    """Offline only. Caller must attest cycle, publication and terrain derivation externally."""
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_sha256 or model not in MODELS or station_id not in STATIONS:
        raise ValueError("forecast identity mismatch")
    station = STATIONS[station_id]
    terrain = json.loads(terrain_raw)
    if terrain.get("schema") != "alp-rc4-sx-station-review/1":
        raise ValueError("expected station-specific reviewed terrain contract")
    if terrain.get("station_id") != station_id or terrain.get("station") != station:
        raise ValueError("terrain coordinates/identity mismatch")
    if terrain.get("review_state") != "APPROVED_FOR_EXPERIMENT":
        raise ValueError("terrain not approved for experiment")
    if terrain.get("sx_method") != "geo05_relieve.sx:300m:30m:7rays:15deg":
        raise ValueError("unexpected Sx derivation")
    tpi = terrain.get("tpi_1000m_m")
    if not finite(tpi):
        raise ValueError("missing reviewed TPI")
    cycle, capture = utc(cycle_utc), utc(captured_utc)
    if not cycle <= capture <= cycle+timedelta(hours=36):
        raise ValueError("capture chronology mismatch")
    row = json.loads(raw)
    # Reuse the RC4 spatial/time checks and common baseline derivation.
    reference = derive(row, station, model, cycle, capture)
    times = [utc(t, True) for t in row["hourly"]["time"]]
    values = []
    for i, t in enumerate(times):
        if not capture < t <= capture+timedelta(days=3):
            continue
        values.append({"valid_utc": t.isoformat(),
                       **wind_endpoint(row, model, i, terrain.get("sx_deg"))})
    return {"schema": "alp-rc4-wind-preparation/1", "model": model,
            "station_id": station_id, "cycle_utc": cycle.isoformat(),
            "captured_utc": capture.isoformat(), "source_sha256": digest,
            "wind_source_sha256": digest,
            "terrain_sha256": hashlib.sha256(terrain_raw).hexdigest(),
            "tpi_1000m_m": tpi, "returned_location": reference["returned_location"],
            "wind_method": "GEO-05 conditional sector Sx; native 10m wind from same payload",
            "values": values, "baseline_records": reference["records"],
            "publication_attested": False, "terrain_derivation_attested": False,
            "skill_verified": False, "operational": False}
