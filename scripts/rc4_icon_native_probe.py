"""Bounded private ICON-EU alias/metadata probe; never changes RC4 producers."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from nwp_station_probe import run_from_metadata

META = "https://api.open-meteo.com/data/{}/static/meta.json"
ENDPOINT = "https://single-runs-api.open-meteo.com/v1/forecast"
DOMAINS = ("dwd_icon_eu", "dwd_icon_eu_native")
ALIASES = ("icon_eu", "dwd_icon_eu_native")
FIELDS = ("temperature_2m", "relative_humidity_2m", "surface_pressure")
LIMIT = 256_000
CUTOVER = datetime(2026, 12, 1, tzinfo=timezone.utc)
POINT = (42.32213, 1.89716)


def clock():
    return datetime.now(timezone.utc)


def get(url):
    try:
        response = urlopen(Request(url, headers={"User-Agent": "MeteoPortinatx-ICON-research/0.1"}), timeout=30)
    except HTTPError as exc:
        response = exc
    with response:
        body = response.read(LIMIT+1)
        if len(body) > LIMIT:
            raise ValueError("response exceeds fixed byte budget")
        return response.status, body


def finite(x):
    return type(x) in (float, int) and math.isfinite(x)


def classify_forecast(status, raw, run):
    try:
        d = json.loads(raw)
    except (ValueError, UnicodeError):
        return "INVALID_RESPONSE" if status == 200 else "HTTP_REJECTED", None
    if not isinstance(d, dict):
        return "INVALID_RESPONSE", None
    if status != 200 or d.get("error"):
        # HTTP 400/404 alone cannot distinguish delay, unsupported alias or parameters.
        reason = d.get("reason")
        return "HTTP_REJECTED_OR_API_ERROR", {"provider_reason": str(reason)[:500]}
    if d.get("utc_offset_seconds") != 0:
        return "INVALID_RESPONSE", None
    loc = [d.get(k) for k in ("latitude", "longitude", "elevation")]
    if (not all(finite(v) for v in loc) or
            not -500 <= loc[2] <= 9000 or
            abs(loc[0]-POINT[0]) > .3 or abs(loc[1]-POINT[1]) > .3):
        return "INVALID_RESPONSE", None
    hourly, units = d.get("hourly"), d.get("hourly_units")
    if not isinstance(hourly, dict) or not isinstance(units, dict):
        return "INVALID_RESPONSE", None
    axis = hourly.get("time")
    expected = {"temperature_2m": "°C", "relative_humidity_2m": "%", "surface_pressure": "hPa"}
    if not isinstance(axis, list) or not axis:
        return "INVALID_RESPONSE", None
    try:
        times = [datetime.fromisoformat(t).replace(tzinfo=timezone.utc)
                 for t in axis if isinstance(t, str) and len(t) == 16]
    except ValueError:
        return "INVALID_RESPONSE", None
    if (len(times) != len(axis) or times[0] != run or
            any(b-a != timedelta(hours=1) for a,b in zip(times,times[1:]))):
        return "INVALID_RESPONSE", None
    counts = {}
    for field in FIELDS:
        vals = hourly.get(field)
        if units.get(field) != expected[field] or not isinstance(vals, list) or len(vals) != len(axis):
            return "INVALID_RESPONSE", None
        counts[field] = sum(finite(v) for v in vals)
    complete = sum(all(finite(hourly[f][i]) for f in FIELDS) for i in range(len(axis)))
    return ("REQUEST_ACCEPTED_INTERMEDIATED" if complete else "NO_COMMON_FIELDS",
            {"returned_location": loc, "known": counts, "common_hours": complete,
             "expected_hours": len(axis), "first_valid_utc": times[0].isoformat(),
             "last_valid_utc": times[-1].isoformat()})


def capture(out, getter=get, now=clock):
    """At most four requests, same native-advertised run, no retries or fallback."""
    out.mkdir(parents=True, exist_ok=False)
    receipt = {"schema": "rc4-icon-native-probe/1", "operational": False,
               "ledger_eligible": False, "source": "Open-Meteo intermediated",
               "cycle_provider_attested": False, "requests": []}
    def request(name, url):
        item = {"name": name, "url": url, "started_utc": now().isoformat()}
        receipt["requests"].append(item)
        try:
            status, raw = getter(url)
            item["received_utc"] = now().isoformat()
            if not isinstance(raw, bytes) or len(raw) > LIMIT:
                raise ValueError("invalid or oversized response")
            path = out / (name+".json")
            path.write_bytes(raw)
            sha = hashlib.sha256(raw).hexdigest()
            if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
                raise ValueError("readback mismatch")
            item.update(http_status=status, bytes=len(raw), sha256=sha, file=path.name,
                        readback_verified=True)
            return item, raw
        except Exception as exc:
            item.update(state="TRANSPORT_OR_BUDGET_ERROR", error_type=type(exc).__name__)
            return item, None
    run = None
    for domain in DOMAINS:
        item, raw = request(domain+"-meta", META.format(domain))
        if raw is None:
            continue
        if item["http_status"] != 200:
            item["state"] = "HTTP_REJECTED"
            continue
        try:
            acquired = datetime.fromisoformat(item["received_utc"])
            d = json.loads(raw)
            advertised = d.get("last_run_initialisation_time")
            if finite(advertised):
                item["advertised_cycle_utc"] = datetime.fromtimestamp(advertised, timezone.utc).isoformat()
            candidate, _ = run_from_metadata(raw, acquired)
            item["state"] = "FRESH_METADATA"
            if domain == DOMAINS[1] and candidate >= CUTOVER:
                run = candidate
        except (ValueError, TypeError, AttributeError, OverflowError, OSError):
            item["state"] = "METADATA_NOT_USABLE"
    if run is not None:
        receipt["requested_cycle_utc"] = run.isoformat()
        for alias in ALIASES:
            url = ENDPOINT+"?"+urlencode({"latitude": POINT[0], "longitude": POINT[1],
                  "elevation": "nan", "cell_selection": "nearest", "models": alias,
                  "run": run.strftime("%Y-%m-%dT%H:%M"), "hourly": ",".join(FIELDS),
                  "timezone": "UTC", "forecast_days": 1})
            item, raw = request(alias+"-forecast", url)
            if raw is not None:
                item["state"], item["summary"] = classify_forecast(item["http_status"], raw, run)
    receipt["request_budget"] = 4
    (out/"receipt.json").write_text(json.dumps(receipt, sort_keys=True, indent=2, allow_nan=False))
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-output", type=Path, required=True)
    args = parser.parse_args()
    # Do not place original receipts in a Git working tree.
    dest = args.private_output.resolve()
    if any((p/".git").exists() for p in (dest, *dest.parents)):
        parser.error("output must be outside a Git working tree")
    result = capture(dest)
    print(json.dumps({"requests": len(result["requests"]), "operational": False,
                      "ledger_eligible": False}))
