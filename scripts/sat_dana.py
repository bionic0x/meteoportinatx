"""Replay Iberian civil days, retaining only regional derivatives and provenance."""

import hashlib
import io
import json
import os
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo("Europe/Madrid")
RADII = (10, 30, 60, 120, 250)


def origin(day):
    if day not in range(17, 21):
        raise ValueError(day)
    return int(datetime(2026, 10, day, tzinfo=LOCAL).timestamp())


def local(t):
    return datetime.fromtimestamp(t, LOCAL).isoformat()


def aggregate(day, blocks, distance):
    start = origin(day)
    coverage = sorted((a, b) for a, b, _ in blocks)
    events = {}
    for _, _, rows in blocks:
        for i, t, lat, lon in rows:
            if start <= t < start + 86400:
                d = distance(39.11, 1.52, lat, lon)
                if d <= 250:
                    events[i, t] = d
    bins = [[] for _ in range(144)]
    for (_, t), d in events.items():
        bins[int((t - start) // 600)].append(d)
    series = []
    for i, ds in enumerate(bins):
        left = start + i * 600
        through = left
        for a, b in coverage:
            if a > through:
                break
            through = max(through, b)
        good = through >= left + 600
        counts = [sum(d <= r for d in ds) for r in RADII] if good else None
        series.append(dict(start=local(left), counts=counts))
    valid = [r for r in series if r["counts"] is not None]
    best = max(valid, key=lambda r: r["counts"], default=None)
    totals = (
        [sum(r["counts"][i] for r in valid) for i in range(len(RADII))]
        if valid
        else None
    )
    nearest = min(events.values(), default=None)
    return dict(
        day=day,
        valid=len(valid),
        radii_km=RADII,
        totals=totals,
        nearest_km=nearest,
        peak=best if best and best["counts"][-1] else None,
        series=series,
    )


def download(product):
    for attempt in range(3):
        try:
            with product.open() as stream:
                raw = stream.read(32 * 1024**2 + 1)
            if len(raw) > 32 * 1024**2 or not zipfile.is_zipfile(io.BytesIO(raw)):
                raise ValueError("Invalid LI product")
            return raw
        except Exception:
            if attempt < 2:
                time.sleep(3 * (attempt + 1))
    return None


def lightning(ds, day):
    from netCDF4 import Dataset
    import sat01_li as li

    start = origin(day)
    c = ds.get_collection(li.COLLECTION)
    products = list(
        c.search(dtstart=li.utc(start - 600), dtend=li.utc(start + 86400 + 600))
    )
    if not 1 <= len(products) <= 155:
        raise ValueError("Unexpected product count")
    blocks, provenance, failed = [], {}, []
    with ThreadPoolExecutor(max_workers=2) as pool:
        for pos in range(0, len(products), 6):
            batch = products[pos : pos + 6]
            for product, raw in zip(batch, pool.map(download, batch)):
                try:
                    decoded = []
                    if not raw:
                        raise ValueError("Transport")
                    with zipfile.ZipFile(io.BytesIO(raw)) as z:
                        for item in z.infolist():
                            if "BODY" in item.filename and item.filename.endswith(
                                ".nc"
                            ):
                                if item.file_size > 64 * 1024**2:
                                    raise ValueError("Size")
                                with Dataset("li", memory=z.read(item)) as f:
                                    decoded.append(li.decode(f))
                    if not decoded:
                        raise ValueError("No body")
                    provenance[str(product)] = hashlib.sha256(raw).hexdigest()
                    blocks.extend(decoded)
                except Exception as exc:
                    failed.append([str(product), type(exc).__name__])
    result = aggregate(day, blocks, li.distance)
    result.update(products=provenance, failed=failed)
    return result


def thermal(ds, report):
    import fsspec
    import sat02_fci as fci
    from sat_hour import stamp

    peak = report["peak"]
    center = (
        datetime.fromisoformat(peak["start"]).timestamp() + 300
        if peak
        else origin(report["day"]) + 12 * 3600
    )
    # Use the nearest scan and its neighbours. Only the local box is summarized.
    c = ds.get_collection("EO:EUM:DAT:0662")
    t = datetime.fromtimestamp(center, timezone.utc)
    candidates = list(
        c.search(dtstart=t - timedelta(minutes=21), dtend=t + timedelta(minutes=21))
    )

    def end(p):
        return stamp(p.sensing_end.isoformat())

    selected = sorted(candidates, key=lambda p: abs(end(p) - center))[:3]
    frames = []
    for p in sorted(selected, key=end):
        try:
            with tempfile.TemporaryDirectory() as folder:
                info = fci.process(p, Path(folder))
                scene = fci.read(
                    [str(Path(folder) / Path(n).name) for n in info["selected"]]
                )
                stats = fci.extract(scene, (1.25, 38.91, 1.79, 39.31))
                frames.append(
                    dict(
                        end=local(end(p)),
                        product=str(p),
                        segments=info["selected"],
                        **stats,
                    )
                )
        except Exception as e:
            frames.append(dict(end=local(end(p)), error=type(e).__name__))
        finally:
            fs = fsspec.filesystem("memory")
            if fs.exists("/sat02"):
                fs.rm("/sat02", recursive=True)
    return frames


def archive(day, raw):
    from archive_store import GDriveStore
    from sat_hour import ROOT_HASH

    if hashlib.sha256(os.environ["GDRIVE_FOLDER_ID"].encode()).hexdigest() != ROOT_HASH:
        raise SystemExit("Unexpected Drive folder")
    store = GDriveStore()
    digest = hashlib.sha256(raw).hexdigest()
    key = f"sat/forensics/2026-10/{day}-{digest}.json"
    store.put(key, raw)
    if store.get(key) != raw:
        raise IOError("Readback mismatch")
    print("SAT verified", day, digest)


def run():
    day = int(os.environ["DAY"])
    origin(day)
    path = Path("dana.json")
    if sys.argv[1] == "archive":
        archive(day, path.read_bytes())
        return
    import eumdac
    import sat01_li

    ds = eumdac.DataStore(sat01_li.oauth_token())
    r = lightning(ds, day)
    print(
        "SAT daily",
        day,
        r["valid"],
        r["totals"],
        r["peak"],
        len(r["failed"]),
        flush=True,
    )
    r["fci"] = []
    try:
        r["fci"] = thermal(ds, r)
    except Exception as exc:
        r["fci_error"] = type(exc).__name__
    path.write_text(json.dumps(r, sort_keys=True, allow_nan=False))
    print(
        "SAT data",
        json.dumps(
            {
                k: v
                for k, v in r.items()
                if k not in ("products", "series", "failed", "fci")
            }
        ),
    )
    print("SAT bins", json.dumps([x["counts"] for x in r["series"]]))
    print(
        "SAT frames",
        json.dumps(
            [
                {k: v for k, v in f.items() if k not in ("product", "segments")}
                for f in r["fci"]
            ]
        ),
    )
    if r["valid"] != 144 or sum("min_ir_105_k" in f for f in r["fci"]) != 3:
        raise SystemExit("Partial evidence")


if __name__ == "__main__":
    try:
        run()
    except Exception as e:
        raise SystemExit("Failure: " + type(e).__name__) from None
