#!/usr/bin/env python3
"""A1.3a: experimental station-aligned single-run capture; NOT a ledger writer.

Extends NWP-05 with a station probe. Only currently advertised runs, no arbitrary
run/time CLI, only future windows after both responses are acquired. CI prints
aggregate metadata, never forecast values. Optional private originals outside repo.
"""
from __future__ import annotations

import argparse
import json
import math
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from nwp_capture import ROOT, META_DET_URL, COMPONENTES_DET, sha256
from ledger_station_catalog import load_candidates
from ledger_station_review import review_queue, distance_m, RECEIPT, CATALOG

UTC = timezone.utc
ENDPOINT = "https://single-runs-api.open-meteo.com/v1/forecast"
MODELS = ("ecmwf_ifs025", "icon_eu", "meteofrance_arome_france_hd")
STATIONS = ("mf-09024004", "mf-09099001", "mf-66082004", "mf-66202001", "mf-66194002")
FIELDS = {"temperature_2m": ("temperature_c", "°C"), "precipitation": ("precipitation_mm", "mm")}
MAX_RUN_AGE = timedelta(hours=36)
MAX_CELL_DISTANCE_M = 30000
VARIANTS = ("RAW_PROVIDER_GRID", "PROVIDER_DOWNSCALED")
ATTRIBUTION = "Open-Meteo, CC BY 4.0; ECMWF, DWD, Météo-France. Noncommercial research."
MAX_BYTES = 4_000_000


def iso(t):
    return t.astimezone(UTC).isoformat().replace("+00:00", "Z")


def clock():
    return datetime.now(UTC)


def finite(v):
    return type(v) in (float, int) and math.isfinite(v)


def get_bytes(url):
    request = urllib.request.Request(url, headers={"User-Agent": "MeteoPortinatx-A1-station-research/0.1"})
    with urllib.request.urlopen(request, timeout=30) as r:
        raw = r.read(MAX_BYTES + 1)
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("invalid response size")
    return raw


def select_stations(root=ROOT):
    cat = load_candidates(root)
    rows = review_queue(root)["review_queue"]
    eligible = {(r["station_id"], r["variable"]) for r in rows
                if r["coverage_pass"] and r["location"] == "MATCH" and r["sheet_sha256"]}
    out = []
    for s in cat["stations"]:
        sid = s["station_id"]
        if sid in STATIONS and all((sid, v) in eligible for v, _ in FIELDS.values()):
            out.append(s)
    if {s["station_id"] for s in out} != set(STATIONS):
        raise ValueError("experimental station set no longer matches pinned receipt")
    return sorted(out, key=lambda x: x["station_id"])


def run_from_metadata(raw, acquired):
    """Select an advertised run, not the clock hour. No guessed availability."""
    d = json.loads(raw)
    val = d.get("last_run_initialisation_time")
    if not finite(val):
        raise ValueError("missing initialization")
    t = datetime.fromtimestamp(val, UTC)
    if t.minute or t.second or t.microsecond or not timedelta(0) <= acquired - t <= MAX_RUN_AGE:
        raise ValueError("stale, future or off-hour initialization")
    av = d.get("last_run_availability_time")
    if finite(av):
        at = datetime.fromtimestamp(av, UTC)
        if not t <= at <= acquired:
            raise ValueError("incoherent availability")
    else:
        at = None
    return t, at


def url_for(model, s, run, variant):
    if model not in MODELS or variant not in VARIANTS:
        raise ValueError("unsupported model/variant")
    q = {"latitude": s["lat"], "longitude": s["lon"], "elevation": "nan" if variant == VARIANTS[0] else s["alt_m"],
         "cell_selection": "nearest", "models": model, "run": run.strftime("%Y-%m-%dT%H:%M"),
         "hourly": ",".join(FIELDS), "temperature_unit": "celsius", "precipitation_unit": "mm",
         "timezone": "UTC", "forecast_days": 3}
    return ENDPOINT + "?" + urllib.parse.urlencode(q)


def parse_response(raw, station, run, variant):
    d = json.loads(raw)
    if not isinstance(d, dict) or d.get("error") or d.get("utc_offset_seconds") != 0:
        raise ValueError("bad response or non-UTC offset")
    loc = [d.get("latitude"), d.get("longitude"), d.get("elevation")]
    if not all(finite(v) for v in loc) or not (-90 <= loc[0] <= 90 and -180 <= loc[1] <= 180):
        raise ValueError("missing returned location")
    if not -500 <= loc[2] <= 9000 or distance_m((station["lat"], station["lon"]), loc) > MAX_CELL_DISTANCE_M:
        raise ValueError("returned location implausible")
    if variant == VARIANTS[1] and abs(loc[2] - station["alt_m"]) > 1:
        raise ValueError("provider did not return requested elevation")
    h, units = d["hourly"], d["hourly_units"]
    times = []
    for label in h["time"]:
        t = datetime.fromisoformat(label)
        if t.tzinfo is None:
            t = t.replace(tzinfo=UTC)
        if t.utcoffset() != timedelta(0) or t.minute or t.second or t.microsecond:
            raise ValueError("invalid hourly label")
        times.append(t)
    if not times or len(times) != len(set(times)) or times != sorted(times):
        raise ValueError("duplicate or unsorted labels")
    out = {}
    for key, (var, unit) in FIELDS.items():
        if units.get(key) != unit or not isinstance(h.get(key), list) or len(h[key]) != len(times):
            raise ValueError("missing series or incompatible units")
        vals = {}
        for t, v in zip(times, h[key]):
            if t < run or not finite(v) or (key == "precipitation" and v < 0):
                continue
            start = t if key == "temperature_2m" else t - timedelta(hours=1)
            if start < run:
                continue
            vals[(start, start + timedelta(hours=1))] = v
        out[var] = vals
    return {"returned_location": loc, "series": out}


def pair_summary(a, b, cutoff, station):
    # Same requested run, same requested point; require same returned horizontal cell
    # (not enough to assert native grid). Unknown values excluded, not replaced by zero.
    same_cell = distance_m(a["returned_location"], b["returned_location"]) <= 1
    counts, records = {}, []
    for var, _unit in FIELDS.values():
        x, y = a["series"][var], b["series"][var]
        common = sorted(w for w in set(x) & set(y) if w[0] > cutoff)
        counts[var] = len(common) if same_cell else 0
        if same_cell:
            for w in common:
                records.append({"variable": var, "valid_from": iso(w[0]), "valid_to": iso(w[1]),
                                "raw_provider": x[w], "provider_downscaled": y[w]})
    return {"same_reported_cell": same_cell,
            "raw_returned_location": a["returned_location"], "downscaled_returned_location": b["returned_location"],
            "provider_reported_delta_z_m": station["alt_m"] - a["returned_location"][2],
            "common_future_windows": counts,
            "system_operational": "UNKNOWN_NO_STATION_SPECIFIC_RELIEF_EVIDENCE",
            "scoring_eligible": False}, records


def capture(*, root=ROOT, get=get_bytes, now=clock, private_dir=None):
    stations = select_stations(root)
    root = Path(root)
    receipt = {"schema": 1, "kind": "A1_EXPERIMENTAL_NWP_PROBE", "as_of": iso(now()),
               "g1": "PENDING", "g2": "PENDING", "campaign_started": False, "ledger_records": 0,
               "attribution": ATTRIBUTION, "private_originals_retained": private_dir is not None,
               "catalog_sha256": sha256((root / CATALOG).read_bytes()),
               "observation_receipt_sha256": sha256((root / RECEIPT).read_bytes()),
               "models": {}, "station_count": len(stations)}
    if private_dir is not None:
        private_dir = Path(private_dir).resolve()
        if private_dir.is_relative_to(root.resolve()):
            raise ValueError("private output must be outside repository")
        private_dir.mkdir(mode=0o700, parents=False, exist_ok=False)

    def retain(name, raw):
        if private_dir is not None:
            with (private_dir / name).open("xb") as f:
                f.write(raw)

    for model in MODELS:
        m = {"status": "UNKNOWN", "station_pairs": {}, "run_provenance": "UNKNOWN"}
        receipt["models"][model] = m
        try:
            components = COMPONENTES_DET[model]
            if len(components) != 1:
                raise ValueError("seamless model not allowed")
            meta_url = META_DET_URL.format(components[0])
            metadata = get(meta_url)
            meta_acquired = now()
            run, avail = run_from_metadata(metadata, meta_acquired)
            retain(model + "-metadata.json", metadata)
            m.update(run_requested_at=iso(run), provider_available_at=iso(avail) if avail else None,
                     metadata_url=meta_url, metadata_sha256=sha256(metadata), metadata_acquired_at=iso(meta_acquired),
                     run_provenance="EXPLICIT_SINGLE_RUN_REQUEST_NOT_PROVIDER_ATTESTED")
        except Exception as exc:
            m["error_type"] = type(exc).__name__
            continue
        for s in stations:
            sid = s["station_id"]
            pair = {"status": "UNKNOWN", "responses": {}}
            m["station_pairs"][sid] = pair
            parsed = []
            try:
                for variant in VARIANTS:
                    url = url_for(model, s, run, variant)
                    before = now()
                    raw = get(url)
                    acquired = now()
                    if acquired < before or acquired < run:
                        raise ValueError("clock chronology")
                    p = parse_response(raw, s, run, variant)
                    retain(f"{model}-{sid}-{variant}.json", raw)
                    pair["responses"][variant] = {"url": url, "request_at": iso(before),
                                                  "acquired_at": iso(acquired), "sha256": sha256(raw)}
                    parsed.append(p)
                cut = now()
                if cut < acquired:
                    raise ValueError("clock moved backwards")
                summary, records = pair_summary(*parsed, cut, s)
                pair.update(summary, cutoff_at=iso(cut),
                            status="CAPTURED_EXPERIMENTAL" if any(summary["common_future_windows"].values()) else "NO_COMPARABLE_FUTURE_WINDOWS")
                retain(f"{model}-{sid}-paired.json", (json.dumps(records, sort_keys=True) + "\n").encode())
            except Exception as exc:
                pair["error_type"] = type(exc).__name__
        if any(p["status"] == "CAPTURED_EXPERIMENTAL" for p in m["station_pairs"].values()):
            m["status"] = "CAPTURED_EXPERIMENTAL"
    if private_dir is not None:
        retain("receipt.json", (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode())
    return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private-dir", type=Path)
    args = p.parse_args()
    r = capture(private_dir=args.private_dir)
    print(json.dumps(r, ensure_ascii=False, sort_keys=True, indent=2))
    return 0 if any(m["status"] == "CAPTURED_EXPERIMENTAL" for m in r["models"].values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
