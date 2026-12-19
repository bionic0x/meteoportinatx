"""Bounded native GFS025 radiation pilot, explicit archived cycle, no operational use."""
import argparse
import hashlib
import json
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

CYCLE = datetime(2026, 12, 18, 6, tzinfo=timezone.utc)
LEADS = (7, 8, 9, 10, 11, 12)
LAT, LON = 42.52, 2.04
LIMIT = 2_000_000
ENDPOINT = "https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl"
PARAMS = {(0, 5, 3): "DLWRF", (0, 5, 192): "DLWRF",
          (0, 4, 7): "DSWRF", (0, 4, 192): "DSWRF"}


def url(lead):
    if type(lead) is not int or not 1 <= lead <= 72:
        raise ValueError("outside bounded pilot")
    day, hour = CYCLE.strftime("%Y%m%d"), CYCLE.strftime("%H")
    return ENDPOINT+"?"+urlencode({"dir": f"/gfs.{day}/{hour}/atmos",
        "file": f"gfs.t{hour}z.pgrb2.0p25.f{lead:03d}",
        "var_DLWRF": "on", "var_DSWRF": "on", "lev_surface": "on",
        "subregion": "", "leftlon": 1.5, "rightlon": 2.5,
        "toplat": 43, "bottomlat": 42})


def validate(meta, lead):
    identity = tuple(meta[k] for k in ("discipline", "parameterCategory", "parameterNumber"))
    name = PARAMS.get(identity)
    if not name or meta["centre"] != "kwbc" or meta["typeOfLevel"] != "surface":
        raise ValueError("unexpected field identity")
    if meta["dataDate"] != int(CYCLE.strftime("%Y%m%d")) or meta["dataTime"] != 600:
        raise ValueError("cycle mismatch")
    if meta["stepType"] != "avg" or meta["stepUnits"] != 1 or meta["endStep"] != lead:
        raise ValueError("unsupported statistic or lead")
    start = meta["startStep"]
    if not isinstance(start, int) or not 0 <= start < lead:
        raise ValueError("invalid averaging interval")
    if meta["units"].replace(" ", "") not in ("Wm**-2", "Wm-2", "W/m^2", "W/m2"):
        raise ValueError("unexpected flux units")
    return name, start


def decode(path, lead):
    import eccodes as ec
    keys = ("discipline", "parameterCategory", "parameterNumber", "centre",
            "typeOfLevel", "dataDate", "dataTime", "stepType", "stepUnits",
            "startStep", "endStep", "units")
    rows = []
    with path.open("rb") as f:
        while True:
            gid = ec.codes_grib_new_from_file(f)
            if gid is None:
                break
            try:
                meta = {k: ec.codes_get(gid, k) for k in keys}
                name, start = validate(meta, lead)
                point = ec.codes_grib_find_nearest(gid, LAT, LON)[0]
                value = float(point["value"])
                if not math.isfinite(value) or not 0 <= value <= 1600 or point["distance"] > 25:
                    raise ValueError("invalid or distant native grid sample")
                packing = {"type": ec.codes_get(gid, "packingType")}
                if packing["type"] == "grid_simple":
                    for key in ("binaryScaleFactor", "decimalScaleFactor", "bitsPerValue", "packingError"):
                        packing[key] = ec.codes_get(gid, key) if ec.codes_is_defined(gid, key) else None
                rows.append({"packing": packing, "field": name, "mean_w_m2": value,
                    "cycle_utc": CYCLE.isoformat(),
                    "interval_start_utc": (CYCLE+timedelta(hours=start)).isoformat(),
                    "interval_end_utc": (CYCLE+timedelta(hours=lead)).isoformat(),
                    "native_lat": float(point["lat"]), "native_lon": float(point["lon"]),
                    "distance_km": float(point["distance"]), "metadata": meta,
                    "hourly_mean": lead-start == 1})
            finally:
                ec.codes_release(gid)
    if len(rows) != 2 or {r["field"] for r in rows} != {"DLWRF", "DSWRF"}:
        raise ValueError("missing or ambiguous messages")
    return rows


def packing_error(row):
    """Decoder-provided simple-packing error; not forecast uncertainty."""
    packing = row.get("packing", {})
    e = packing.get("packingError")
    if packing.get("type") == "grid_simple" and type(e) in (float,int) and math.isfinite(e) and e >= 0:
        return e
    return None


def residual_bounds(value, n, m, a, b):
    ea, eb = packing_error(a), packing_error(b)
    if ea is None or eb is None:
        return None
    error = n*ea + m*eb
    low, high = max(0., value-error), min(1600., value+error)
    if low > high:
        raise ValueError("residual outside packing uncertainty")
    return [low, high]


def hourly_difference(a, b):
    """Difference integrated nested averages, not an interpolation."""
    identity = ("field", "cycle_utc", "native_lat", "native_lon", "interval_start_utc")
    if any(a[k] != b[k] for k in identity):
        raise ValueError("different field, cycle, cell or averaging origin")
    if a["metadata"]["stepType"] != "avg" or b["metadata"]["stepType"] != "avg":
        raise ValueError("not native averages")
    if any(a["metadata"][k] != b["metadata"][k] for k in
           ("discipline", "parameterCategory", "parameterNumber", "centre", "typeOfLevel", "units")):
        raise ValueError("incompatible metadata")
    start = datetime.fromisoformat(a["interval_start_utc"])
    end_a = datetime.fromisoformat(a["interval_end_utc"])
    end_b = datetime.fromisoformat(b["interval_end_utc"])
    n = (end_a-start).total_seconds()/3600
    m = (end_b-start).total_seconds()/3600
    if n <= 0 or m-n != 1:
        raise ValueError("not consecutive nested hourly averages")
    x, y = a["mean_w_m2"], b["mean_w_m2"]
    if not all(math.isfinite(v) and 0 <= v <= 1600 for v in (x,y)):
        raise ValueError("invalid input flux")
    value = m*y-n*x
    bounds = residual_bounds(value, n, m, a, b)
    scalar_valid = 0 <= value <= 1600
    if not scalar_valid and bounds is None:
        raise ValueError("nonphysical residual flux")
    return {"raw_residual_w_m2": value, "packing_bounds_w_m2": bounds,
            "usable_as_scalar": scalar_valid, "field": b["field"], "cycle_utc": b["cycle_utc"],
            "interval_start_utc": a["interval_end_utc"],
            "interval_end_utc": b["interval_end_utc"],
            "native_lat": b["native_lat"], "native_lon": b["native_lon"],
            "mean_w_m2": value if scalar_valid else None, "method": "nested_native_average_difference",
            "source_intervals": [a["metadata"], b["metadata"]]}


def run(out, leads=LEADS):
    leads = tuple(leads)
    if not leads or leads != tuple(sorted(set(leads))) or any(type(i) is not int or not 1 <= i <= 72 for i in leads):
        raise ValueError("invalid bounded lead plan")
    out.mkdir(parents=True, exist_ok=True)
    receipt = {"schema": "alp-native-gfs-radiation/1", "model": "GFS025",
               "requested_cycle": CYCLE.isoformat(), "retrospective": True,
               "operational": False, "point": [LAT, LON], "requested_leads": list(leads), "leads": {}}
    for i, lead in enumerate(leads):
        if i:
            time.sleep(10)  # NOAA NOMADS responsible-use guidance
        source = url(lead)
        record = {"request": source, "status": "UNKNOWN"}
        receipt["leads"][str(lead)] = record
        try:
            with urlopen(Request(source, headers={"User-Agent": "MeteoPortinatx research"}), timeout=40) as r:
                raw = r.read(LIMIT+1)
            if len(raw) > LIMIT:
                raise ValueError("byte limit exceeded")
            path = out / f"gfs-f{lead:03d}.grib2"
            path.write_bytes(raw)
            record.update(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
            record["rows"] = decode(path, lead)
            record["status"] = "DECODED"
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            record.update(error_type=type(exc).__name__, http_status=getattr(exc, "code", None))
            if record["http_status"] == 429:
                break
    hourly = []
    rejected = []
    uncertain = []
    for lead in leads:
        prev = receipt["leads"].get(str(lead-1), {})
        curr = receipt["leads"].get(str(lead), {})
        for b in curr.get("rows", []):
            if b["hourly_mean"]:
                hourly.append({**b, "method": "native_hourly_mean", "source_sha256": curr["sha256"]})
                continue
            a = next((r for r in prev.get("rows", []) if r["field"] == b["field"]), None)
            if a is None:
                continue
            try:
                row = hourly_difference(a, b)
                target = hourly if row["usable_as_scalar"] else uncertain
                target.append({**row, "source_sha256": [prev["sha256"], curr["sha256"]]})
            except ValueError as exc:
                rejected.append({"lead": lead, "field": b["field"], "reason": str(exc)})
    receipt["hourly_rows"] = hourly
    receipt["hourly_rejections"] = rejected
    receipt["hourly_interval_only"] = uncertain
    receipt["hourly_scalar_count"] = len(hourly)
    receipt["expected_field_hours"] = 2*len(leads)
    (out/"receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False)+"\n")
    print(json.dumps(receipt, allow_nan=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--full-72h", action="store_true")
    a = p.parse_args()
    run(a.out, range(1,73) if a.full_72h else LEADS)
