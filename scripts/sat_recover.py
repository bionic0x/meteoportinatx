"""Recover one paired observation per missing closed UTC hour. Never issue alerts."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import json
import os
import tempfile
import sys

UTC = timezone.utc
START = datetime(2026, 12, 21, tzinfo=UTC)


def missing(store, now, hours=24):
    stop = (now - timedelta(minutes=10)).replace(minute=0, second=0, microsecond=0)
    names = {}
    for i in range(hours, 0, -1):
        instant = stop - timedelta(hours=i)
        if instant < START:
            continue
        day = instant.strftime("%Y/%m/%d")
        name = instant.strftime("%H.json")
        for group in ("hourly", "recovered"):
            folder = f"sat/{group}/{day}"
            if folder not in names:
                names[folder] = set(store.list(folder))
            if name in names[folder]:
                break
        else:
            yield instant


def persist(store, row):
    slot = datetime.fromisoformat(row["slot_utc"])
    if not row["paired"] or row["mode"] != "historical" or row["received_at"] is not None:
        raise ValueError("unverified pair")
    path = slot.strftime("sat/recovered/%Y/%m/%d/%H.json")
    data = json.dumps(row, sort_keys=True, allow_nan=False).encode()
    if not store.stat(path):
        store.put(path, data)
    actual = store.get(path)
    if actual != data:
        raise IOError("different checkpoint")
    print("verified", path, hashlib.sha256(actual).hexdigest())


def recover(slot):
    import eumdac
    import sat01_li as li
    import sat02_fci as fci
    import sat_hour
    point = slot + timedelta(minutes=41)
    catalog = eumdac.DataStore(fci.oauth_token()).get_collection("EO:EUM:DAT:0662")
    product, = catalog.search(dtstart=point, dtend=point+timedelta(minutes=1))
    with tempfile.TemporaryDirectory() as tmp:
        scene = fci.process(product, Path(tmp))
    target = sat_hour.stamp(scene["through"])
    records = {}
    li.fetch(target+120, records)
    ends = [b for blocks in records.values() for _, b, _ in blocks if abs(b-target)<=120]
    closest = min(ends, key=lambda x: abs(x-target))
    lightning = li.summarize(records, closest)
    result = sat_hour.combine(lightning, scene, max(closest,target))
    if not all(slot.timestamp()<=t<slot.timestamp()+3600 for t in (closest,target)):
        raise ValueError("wrong hour")
    result.pop("captured")
    lightning["coverage_at_reference"] = lightning.pop("state")
    lightning["state"] = "HISTORICAL"
    lightning["reference_utc"] = lightning.pop("generated")
    return dict(result, schema="sat.recovered.v1", mode="historical", received_at=None,
                slot_utc=slot.isoformat(), reconstructed_at=datetime.now(UTC).isoformat())


def main():
    import sat_hour
    from archive_store import GDriveStore
    if hashlib.sha256(os.environ["GDRIVE_FOLDER_ID"].encode()).hexdigest()!=sat_hour.ROOT_HASH:
        raise ValueError("wrong Drive folder")
    store = GDriveStore()
    if sys.argv[1:] == ["plan"]:
        slots = list(missing(store,datetime.now(UTC)))[:10]
        Path("slots.json").write_text(json.dumps([s.isoformat() for s in slots]))
        print("planned", len(slots))
    elif sys.argv[1:] == ["archive"]:
        for p in sorted(Path("pairs").glob("*.json")):
            persist(store,json.loads(p.read_text()))
    else:
        raise ValueError("unknown mode")


if __name__ == "__main__":
    if sys.argv[1:] == ["collect"]:
        Path("pairs").mkdir(exist_ok=True)
        errors = 0
        for t in json.loads(Path("slots.json").read_text()):
            try:
                pair = recover(datetime.fromisoformat(t))
                if not pair["paired"]:
                    raise ValueError("unpaired")
                Path("pairs",t[:13]+".json").write_text(json.dumps(pair,allow_nan=False))
                print("reconstructed",t,pair["offset_seconds"])
            except Exception as exc:
                errors+=1
                print("missing",t,type(exc).__name__)
        sys.exit(bool(errors))
    else:
        main()
