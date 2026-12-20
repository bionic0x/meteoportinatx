"""Experimental MTG LI transport coverage and cumulative flash counts."""
import gzip
import json
import math
import os
import re
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

COLLECTION = "EO:EUM:DAT:0691"
CENTRES = {"portinatx": (39.11, 1.52), "pirineo": (42.5, 1.9)}
RADII = (10, 30, 60, 120, 250)
CACHE = Path("sat-li/buffer.json.gz")


def distance(a, b, x, y):
    a, b, x, y = map(math.radians, (a, b, x, y))
    h = math.sin((a-x)/2)**2 + math.cos(a)*math.cos(x)*math.sin((b-y)/2)**2
    return 12742 * math.asin(math.sqrt(min(1, h)))


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc)


def epoch(s):
    if re.fullmatch(r"[0-9]{14}", s):
        return datetime.strptime(s, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc).timestamp()
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise ValueError("Missing UTC offset")
    return d.timestamp()


def decode(ds):
    import numpy as np
    from netCDF4 import num2date
    start, end = map(epoch, (ds.time_coverage_start, ds.time_coverage_end))
    if not 0 < end-start <= 600:
        raise ValueError("Invalid coverage")
    v = ds.variables["flash_time"]
    cols = [ds.variables[k][:] for k in ("flash_id", "flash_time", "latitude", "longitude")]
    if any(np.ma.is_masked(c) for c in cols):
        raise ValueError("Missing flash fields")
    # Broad geographic prefilter before converting individual timestamps.
    latitudes, longitudes = cols[2:]
    nearby = ((latitudes >= 36) & (latitudes <= 46) &
              (longitudes >= -3) & (longitudes <= 7))
    cols = [c[nearby] for c in cols]
    rows = []
    for fid, raw, lat, lon in zip(*cols, strict=True):
        dt = num2date(raw, v.units, calendar=getattr(v, "calendar", "standard"),
                      only_use_cftime_datetimes=False, only_use_python_datetimes=True)
        t = dt.replace(tzinfo=timezone.utc).timestamp()
        if not (-90 <= lat <= 90 and -180 <= lon <= 180 and start-60 <= t <= end):
            raise ValueError("Invalid flash")
        if any(distance(*p, lat, lon) <= 250 for p in CENTRES.values()):
            rows.append([int(fid), t, float(lat), float(lon)])
    return [start, end, rows]


def oauth_token():
    from eumdac.token import Creds, OAuth2Token
    user, password = os.getenv("EUMDAC_USER"), os.getenv("EUMDAC_PW")
    if not user or not password:
        raise RuntimeError("Missing EUMDAC_USER or EUMDAC_PW")
    return OAuth2Token().set_credentials(Creds(user=user, pw=password))


def fetch(now, records):
    import eumdac
    from netCDF4 import Dataset
    token = oauth_token()
    collection = eumdac.DataStore(token).get_collection(COLLECTION)
    errors = 0
    for product in collection.search(dtstart=utc(now-5400), dtend=utc(now)):
        key = str(product)
        if key in records:
            continue
        try:
            blocks = []
            with product.open() as stream, tempfile.TemporaryFile() as tmp:
                while data := stream.read(1024*1024):
                    tmp.write(data)
                    if tmp.tell() > 128*1024**2:
                        raise ValueError("Oversized product")
                tmp.seek(0)
                if zipfile.is_zipfile(tmp):
                    with zipfile.ZipFile(tmp) as z:
                        for item in z.infolist():
                            if item.filename.lower().endswith(".nc") and "BODY" in item.filename.upper():
                                if item.file_size > 64*1024**2:
                                    raise ValueError("Oversized member")
                                with Dataset("li", memory=z.read(item)) as ds:
                                    blocks.append(decode(ds))
                else:
                    tmp.seek(0)
                    with Dataset("li", memory=tmp.read()) as ds:
                        blocks.append(decode(ds))
            if not blocks:
                raise ValueError("Missing BODY")
            records[key] = blocks
        except Exception as exc:
            print("Rejected LI product", type(exc).__name__)
            errors += 1
    return errors


def summarize(records, now, errors=0):
    spans, events = [], {}
    for key, blocks in records.items():
        match = re.search(r"MTI[0-9]+|MTG-I[0-9]+", key)
        platform = match.group() if match else "MTG"
        for a, b, rows in blocks:
            if now-5400 < b <= now:
                spans.append((a, b))
                for fid, t, lat, lon in rows:
                    events[platform, fid, t] = (lat, lon)
    end = max((b for a, b in spans), default=None)
    start = end
    for a, b in sorted(spans, reverse=True):
        if b >= start:
            start = min(a, start)
    state = "UNAVAILABLE"
    counts = {}
    if end is not None:
        state = "PARTIAL" if errors or end-start < 1800 else (
            "FRESH" if now-end <= 600 else "DELAYED")
    for name, point in CENTRES.items():
        distances = [(t, distance(*point, *xy)) for (_, _, t), xy in events.items()]
        counts[name] = {
            str(m): {str(r): sum(end-60*m <= t < end and d <= r for t, d in distances)
                     for r in RADII}
            if end is not None and not errors and end-start >= 60*m else None
            for m in (5, 15, 30)}
    return dict(version=1, collection=COLLECTION, generated=utc(now).isoformat(),
                through=utc(end).isoformat() if end is not None else None,
                state=state, errors=errors, counts=counts)


def run():
    import jsonschema
    now = datetime.now(timezone.utc).timestamp()
    records = {}
    try:
        with gzip.open(CACHE, "rt") as f:
            records = {k: v for k, v in json.load(f).items()
                       if v and all(now-5400 < a < b <= now for a, b, rows in v)}
    except (OSError, EOFError, ValueError, TypeError, AttributeError):
        print("Cold start")
    try:
        errors = fetch(now, records)
    except Exception as exc:
        print("LI fetch failed", type(exc).__name__)
        errors = 1
    now = datetime.now(timezone.utc).timestamp()
    result = summarize(records, now, errors)
    jsonschema.validate(result, json.loads(Path("schemas/sat01.json").read_text()))
    Path("sat01.json").write_text(json.dumps(result, indent=2))
    CACHE.parent.mkdir(exist_ok=True)
    with gzip.open(CACHE.with_suffix(".tmp"), "wt") as f:
        json.dump({k: v for k, v in records.items()
                   if all(now-5400 <= a < b <= now for a, b, rows in v)}, f)
    CACHE.with_suffix(".tmp").replace(CACHE)
    print(result["state"])
    if errors or result["state"] != "FRESH":
        raise SystemExit(1)


if __name__ == "__main__":
    run()
