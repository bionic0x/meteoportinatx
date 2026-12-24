"""Adaptive satellite cycle. Only summaries and the 90-minute LI buffer are cached."""
import gzip
import hashlib
import json
import os
import sys
import time
from pathlib import Path

if __package__:
    from . import sat_hour as hour
else:
    import sat_hour as hour

STATE = Path("sat-li/cycle.json")
CHECKPOINT = Path("checkpoint.json")


def load():
    try:
        state = json.loads(STATE.read_text())
        if isinstance(state, dict) and state.get("version") == 1:
            return state
    except (OSError, ValueError):
        pass
    return {"version": 1}


def save(state):
    STATE.parent.mkdir(exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, allow_nan=False))
    tmp.replace(STATE)


def plan(li, state, now, unstable=False):
    activity = state.get("activity")
    if activity is not None and not 0 <= now-activity <= 3600:
        activity = None
    fresh = (li.get("state") == "FRESH" and not li.get("errors") and li.get("through")
             and 0 <= now-hour.stamp(li["through"]) <= 600)
    counts = [li.get("counts", {}).get(k, {}).get("30") or {}
              for k in ("pirineo", "portinatx")]
    values = [c.get("250") for c in counts]
    valid = fresh and all(type(x) is int and x >= 0 for x in values)
    if unstable or (valid and any(values)):
        activity = now
    minutes = 30 if valid and activity is None else 10
    last = state.get("last_fci")
    # A two-minute allowance absorbs runner jitter. Missing data forces an attempt.
    due = (last is None or last > now or now-last >= minutes*60-120
           or (minutes == 10 and state.get("minutes") == 30))
    return minutes, activity, due


def observe(module, path, fallback):
    path.unlink(missing_ok=True)
    try:
        module.run()
        return json.loads(path.read_text())
    except (Exception, SystemExit) as exc:
        print("SAT observation rejected", path.name, type(exc).__name__)
        if path.name == "sat01.json" and path.exists():
            return json.loads(path.read_text())
        return fallback


def should_sample(due, event, adaptive):
    return due or (event != "schedule" and not adaptive)


def collect():
    import sat01_li
    import sat02_fci
    state = load()
    li = observe(sat01_li, Path("sat01.json"), {"state":"UNAVAILABLE","errors":1})
    minutes, activity, due = plan(li, state, time.time(), os.getenv("UNSTABLE") == "true")
    state.update(minutes=minutes, activity=activity)
    print("SAT requested FCI minutes", minutes, "due", due)
    if not should_sample(due, os.getenv("GITHUB_EVENT_NAME"),
                         os.getenv("SAT_ADAPTIVE") == "true"):
        save(state)
        return
    fci = observe(sat02_fci, Path("sat02.json"), {})
    now = time.time()
    records = {}
    if sat01_li.CACHE.exists():
        with gzip.open(sat01_li.CACHE, "rt") as src:
            records = json.load(src)
    if fci:
        fci["recommended_minutes"] = minutes
    result = hour.align(li, fci, now, records, sat01_li.summarize)
    print("SAT alignment", result["offset_seconds"], "paired", result["paired"])
    if result["paired"]:
        state["last_fci"] = now
    else:
        state.pop("last_fci", None)
    state["latest"] = result
    save(state)
    CHECKPOINT.write_text(json.dumps(result, sort_keys=True, allow_nan=False))


def archive(store, data, state):
    record = json.loads(data)
    dt = hour.datetime.fromtimestamp(hour.stamp(record["captured"]), hour.timezone.utc)
    slot = dt.strftime("%Y/%m/%d/%H")
    key = "complete" if record["paired"] else "partial"
    if state.get("complete") == slot or state.get(key) == slot:
        return "cached"
    status = hour.persist(store, data)
    if record["paired"]:
        restored = store.get("sat/hourly/" + slot + ".json")
        prior = json.loads(restored)
        rebuilt = hour.combine(prior["li"], prior["fci"], hour.stamp(prior["captured"]))
        if (not rebuilt["paired"] or rebuilt["offset_seconds"] != prior["offset_seconds"]
                or prior["schema"] != rebuilt["schema"] or prior["paired"] is not True):
            raise ValueError("Invalid restored satellite checkpoint")
        print("SAT restored SHA256", hashlib.sha256(restored).hexdigest())
    state[key] = slot
    return status


if __name__ == "__main__":
    if sys.argv[1:] == ["collect"]:
        collect()
    elif sys.argv[1:] == ["archive"]:
        from archive_store import GDriveStore
        if hashlib.sha256(os.environ["GDRIVE_FOLDER_ID"].encode()).hexdigest() != hour.ROOT_HASH:
            raise SystemExit("Unexpected Drive root")
        state = load()
        try:
            print("SAT archive", archive(GDriveStore(), CHECKPOINT.read_bytes(), state))
            save(state)
        except Exception as exc:
            raise SystemExit("Archive failed: "+type(exc).__name__) from None
        if not json.loads(CHECKPOINT.read_text())["paired"]:
            raise SystemExit("Partial observations")
    else:
        raise SystemExit("Expected collect or archive")
