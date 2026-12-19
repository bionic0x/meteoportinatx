"""Bounded native GFS025 radiation pilot, explicit archived cycle, no operational use."""
import argparse
import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

CYCLE = datetime(2026, 12, 18, 6, tzinfo=timezone.utc)
LEADS = (9, 10, 12)
LAT, LON = 42.52, 2.04
LIMIT = 2_000_000
ENDPOINT = "https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl"
PARAMS = {(0, 5, 3): "DLWRF", (0, 5, 192): "DLWRF",
          (0, 4, 7): "DSWRF", (0, 4, 192): "DSWRF"}


def url(lead):
    if lead not in LEADS:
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
                rows.append({"field": name, "mean_w_m2": value,
                    "cycle_utc": CYCLE.isoformat(),
                    "interval_start_utc": (CYCLE+timedelta(hours=start)).isoformat(),
                    "interval_end_utc": (CYCLE+timedelta(hours=lead)).isoformat(),
                    "native_lat": float(point["lat"]), "native_lon": float(point["lon"]),
                    "distance_km": float(point["distance"]), "metadata": meta,
                    "hourly_mean": lead-start == 1})
            finally:
                ec.codes_release(gid)
    if not rows or len({r["field"] for r in rows}) != len(rows):
        raise ValueError("missing or ambiguous messages")
    return rows


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    receipt = {"schema": "alp-native-gfs-radiation/1", "model": "GFS025",
               "requested_cycle": CYCLE.isoformat(), "retrospective": True,
               "operational": False, "point": [LAT, LON], "leads": {}}
    for lead in LEADS:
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
    (out/"receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False)+"\n")
    print(json.dumps(receipt, allow_nan=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    run(p.parse_args().out)
