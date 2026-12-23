"""Reconstruct the October 19 FCI sequence. Historical, no current alert."""

import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo("Europe/Madrid")
BOX = (1.25, 38.91, 1.79, 39.31)


def start(hour):
    if hour not in (4, 5, 6):
        raise ValueError("outside peak window")
    return datetime(2026, 10, 19, hour, tzinfo=LOCAL).astimezone(timezone.utc)


def slots(products, hour):
    from datetime import timezone

    t = start(hour)
    result = {}
    for product in products:
        end = product.sensing_end
        if not end.tzinfo:
            end = end.replace(tzinfo=timezone.utc)
        sec = (end - t).total_seconds()
        if 0 <= sec < 3600:
            k = int(sec // 600)
            if k in result:
                raise ValueError("ambiguous scan")
            result[k] = (end, product)
    return result


def observe(hour):
    import eumdac
    import fsspec
    import sat02_fci as fci
    import numpy as np

    c = eumdac.DataStore(fci.oauth_token()).get_collection("EO:EUM:DAT:0662")
    t = start(hour)
    scans = slots(
        c.search(dtstart=t - timedelta(minutes=11), dtend=t + timedelta(hours=1)), hour
    )
    rows = []
    for k in range(6):
        if k not in scans:
            continue
        end, product = scans[k]
        for attempt in range(2):
            try:
                with tempfile.TemporaryDirectory() as dest:
                    result = fci.process(product, Path(dest))
                    scene = fci.read(
                        [
                            str(Path(dest) / Path(name).name)
                            for name in result["selected"]
                        ]
                    )
                    stats = fci.extract(scene, BOX)
                    ir = scene["ir_105"]
                    area = ir.attrs["area"]
                    x, y = area.get_array_coordinates_from_lonlat(1.52, 39.11)
                    point = float(ir[round(float(y)), round(float(x))].values)
                    stats.update(
                        end=end.astimezone(LOCAL).isoformat(),
                        slot=k,
                        point_k=point if np.isfinite(point) and point > 0 else None,
                    )
                    print("SAT frame", json.dumps(stats, allow_nan=False), flush=True)
                    rows.append(
                        dict(stats, product=str(product), segments=result["selected"])
                    )
                break
            except Exception as exc:
                print("SAT rejected", k, attempt, type(exc).__name__, flush=True)
            finally:
                fs = fsspec.filesystem("memory")
                if fs.exists("/sat02"):
                    fs.rm("/sat02", recursive=True)
    return rows


def save(raw, hour):
    from sat_hour import ROOT_HASH
    from archive_store import GDriveStore

    if hashlib.sha256(os.environ["GDRIVE_FOLDER_ID"].encode()).hexdigest() != ROOT_HASH:
        raise ValueError("wrong folder")
    digest = hashlib.sha256(raw).hexdigest()
    key = f"sat/forensics/2026-10/fci-19-{hour:02d}-{digest}.json"
    store = GDriveStore()
    store.put(key, raw)
    if store.get(key) != raw:
        raise IOError("readback mismatch")
    print("SAT verified", hour, digest)


if __name__ == "__main__":
    hour = int(os.environ["HOUR"])
    start(hour)
    path = Path("peak.json")
    try:
        if sys.argv[1:] == ["collect"]:
            rows = observe(hour)
            path.write_text(json.dumps(rows, sort_keys=True, allow_nan=False))
            if len(rows) != 6:
                raise SystemExit("incomplete")
        elif sys.argv[1:] == ["archive"]:
            save(path.read_bytes(), hour)
        else:
            raise SystemExit("collect or archive")
    except Exception as e:
        raise SystemExit(type(e).__name__) from None
