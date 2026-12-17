"""Read-only GFS single-run diagnostic; retain raw bytes, never score forecasts."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

MODEL = "ncep_gfs025"
META = "https://api.open-meteo.com/data/" + MODEL + "/static/meta.json"
ENDPOINT = "https://single-runs-api.open-meteo.com/v1/forecast"
GROUPS = {
    "temperature": ["temperature_2m"],
    "humidity": ["relative_humidity_2m"],
    "dewpoint": ["dew_point_2m"],
    "pressure": ["surface_pressure"],
    "isobaric": ["temperature_850hPa", "relative_humidity_850hPa", "geopotential_height_850hPa"],
    "surface_combined": ["temperature_2m", "relative_humidity_2m", "dew_point_2m", "surface_pressure"],
}
LIMIT = 4_000_000

def capture(url, path):
    start = datetime.now(timezone.utc).isoformat()
    try:
        with urlopen(Request(url, headers={"User-Agent": "ALP-RC4-research"}), timeout=30) as response:
            status, raw = response.status, response.read(LIMIT + 1)
    except HTTPError as exc:
        status, raw = exc.code, exc.read(LIMIT + 1)
    except (URLError, TimeoutError) as exc:
        return {"url": url, "started_at": start, "error_type": type(exc).__name__}
    if len(raw) > LIMIT:
        return {"url": url, "status": status, "error_type": "OversizedResponse"}
    path.write_bytes(raw)
    return {"url": url, "status": status, "started_at": start,
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "file": path.name, "sha256": hashlib.sha256(raw).hexdigest()}

def summarize(raw, fields):
    import math
    d = json.loads(raw)
    h, units = d.get("hourly", {}), d.get("hourly_units", {})
    return {f: {"unit": units.get(f), "length": len(h.get(f, [])),
                "finite": sum(type(v) in (int, float) and math.isfinite(v) for v in h.get(f, []))}
            for f in fields}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    report = {"schema": "alp-gfs-diagnostic/1", "model": MODEL, "scoring_eligible": False, "probes": {}}
    meta = capture(META, args.out / "metadata.json")
    report["metadata"] = meta
    try:
        from nwp_station_probe import run_from_metadata
        if meta.get("status") != 200:
            raise ValueError("metadata unavailable")
        run, _ = run_from_metadata((args.out / "metadata.json").read_bytes(), datetime.now(timezone.utc))
        report["requested_cycle"] = run.isoformat()
        for name, fields in GROUPS.items():
            url = ENDPOINT + "?" + urlencode({"latitude": 42.38603, "longitude": 1.86639,
                "elevation": "nan", "cell_selection": "nearest", "models": MODEL,
                "run": run.strftime("%Y-%m-%dT%H:%M"), "hourly": ",".join(fields),
                "timezone": "UTC", "forecast_days": 4})
            path = args.out / (name + ".json")
            entry = capture(url, path)
            report["probes"][name] = entry
            if entry.get("status") == 200 and path.exists():
                try:
                    entry["fields"] = summarize(path.read_bytes(), fields)
                except (ValueError, TypeError, AttributeError) as exc:
                    entry["parse_error"] = type(exc).__name__
    except (ValueError, KeyError, TypeError) as exc:
        report["error_type"] = type(exc).__name__
    (args.out / "diagnostic.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    print(json.dumps(report, allow_nan=False))
    return 0 if len(report["probes"]) == len(GROUPS) else 1

if __name__ == "__main__":
    raise SystemExit(main())
