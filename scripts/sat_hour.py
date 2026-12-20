"""One private UTC checkpoint of LI and FCI. Raw files stay on the runner."""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT_HASH = "59a86f0db2efcca704eaf72d36571ec8ba82f011c7ad23409ab16e251f4cd7fe"


def stamp(value):
    dt = datetime.fromisoformat(value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else ""))
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp()


def combine(li, fci, now):
    a = stamp(li["through"]) if li.get("through") else None
    b = stamp(fci["through"]) if fci.get("through") else None
    delta = b-a if a is not None and b is not None else None
    paired = (li["state"] == "FRESH" and not li["errors"] and delta is not None
              and abs(delta) <= 600 and 0 <= now-a <= 900 and 0 <= now-b <= 1200
              and all(fci["regions"][k]["valid_fraction"] >= .95 for k in ("pirineo", "portinatx")))
    return dict(schema="sat.hour.v1", captured=datetime.fromtimestamp(now, timezone.utc).isoformat(),
                li=li, fci=fci, offset_seconds=delta, paired=paired)


def align(latest, fci, now, records, summarize):
    result = combine(latest, fci, now)
    if not fci.get("through") or latest["state"] != "FRESH" or latest["errors"]:
        return result
    target = stamp(fci["through"])
    ends = [b for blocks in records.values() for _, b, _ in blocks
            if 0 <= now-b <= 900 and abs(target-b) <= 600]
    if ends:
        nearest = min(ends, key=lambda b: (abs(target-b), b))
        historical = summarize(records, nearest)
        candidate = combine(historical, fci, now)
        if candidate["paired"]:
            candidate.update(latest_li=latest, li_reference="replay_at_product_end")
            return candidate
    return result


def collect():
    import sat01_li
    import sat02_fci
    for name, module in (("sat01.json", sat01_li), ("sat02.json", sat02_fci)):
        Path(name).unlink(missing_ok=True)
        try:
            module.run()
        except (SystemExit, Exception) as exc:
            print("SAT", name, type(exc).__name__)
    def read(path, fallback):
        return json.loads(Path(path).read_text()) if Path(path).exists() else fallback
    import gzip
    records = {}
    if sat01_li.CACHE.exists():
        with gzip.open(sat01_li.CACHE,"rt") as src:
            records = json.load(src)
    result = align(read("sat01.json", {"state":"UNAVAILABLE","errors":1}),
                   read("sat02.json", {}), datetime.now(timezone.utc).timestamp(),
                   records, sat01_li.summarize)
    print("SAT states",result["li"]["state"],result["offset_seconds"],result["paired"])
    Path("checkpoint.json").write_text(json.dumps(result, sort_keys=True, allow_nan=False))


def persist(store, data):
    record = json.loads(data)
    dt = datetime.fromtimestamp(stamp(record["captured"]), timezone.utc)
    target = dt.strftime("sat/hourly/%Y/%m/%d/%H")
    if not record["paired"]:
        target += "-partial-" + hashlib.sha256(data).hexdigest()[:16]
    target += ".json"
    if store.stat(target):
        prior = json.loads(store.get(target))
        if (prior["schema"] != record["schema"] or prior["paired"] != record["paired"]
                or int(stamp(prior["captured"])//3600) != int(dt.timestamp()//3600)):
            raise ValueError("Invalid existing checkpoint")
        return "existing"
    store.put(target, data)
    if store.get(target) != data:
        raise IOError("Readback mismatch")
    return "verified"


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["collect"]:
        collect()
    elif sys.argv[1:] == ["archive"]:
        from archive_store import GDriveStore
        if hashlib.sha256(os.environ["GDRIVE_FOLDER_ID"].encode()).hexdigest() != ROOT_HASH:
            raise SystemExit("Drive folder does not match project")
        data = Path("checkpoint.json").read_bytes()
        try:
            print("SAT Drive", persist(GDriveStore(), data), hashlib.sha256(data).hexdigest())
        except Exception as e:
            raise SystemExit("Drive failed: "+type(e).__name__) from None
        if not json.loads(data)["paired"]:
            raise SystemExit("Partial observations")
    else:
        raise SystemExit("Expected collect or archive")
