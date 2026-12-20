"""Shared Open-Meteo request construction and bounded transport.

Provider products, endpoints, fields, units, cycle/receipt policy, quotas and
retry policy belong to the caller. No product alias or forecast reuse.
"""
from urllib.parse import urlencode

ENSEMBLE_URL = "https://ensemble-api.open-meteo.com/v1/ensemble"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


def model_url(endpoint, model, points, fields, days, *, profile=False):
    if endpoint not in (ENSEMBLE_URL, FORECAST_URL) or profile and endpoint != FORECAST_URL:
        raise ValueError("unsupported endpoint")
    # Keep query order and exact declared product slug: receipts depend on it.
    query = {"latitude": ",".join(str(p["lat"]) for p in points),
             "longitude": ",".join(str(p["lon"]) for p in points),
             "elevation": ",".join("nan" if profile else str(p["elevation"]) for p in points),
             "models": model, "hourly": ",".join(fields), "forecast_days": days,
             "timezone": "UTC"}
    if profile:
        query["wind_speed_unit"] = "ms"
    return endpoint + "?" + urlencode(query)


def read_bounded(request, limit, timeout, opener, message):
    # The caller retains its own HTTP/backoff policy and raw byte receipts.
    with opener(request, timeout=timeout) as response:
        raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(message)
    return raw
