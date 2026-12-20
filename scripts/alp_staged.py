"""Experimental, append-only XEMA snapshots and gated IFS025 station profiles."""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from urllib.parse import urlencode
from urllib.request import urlopen
from archive_store import make_store

UTC = timezone.utc
XEMA = "https://analisi.transparenciacatalunya.cat/resource/nzvn-apee.json"
META = "https://api.open-meteo.com/data/ecmwf_ifs025/static/meta.json"
SINGLE = "https://single-runs-api.open-meteo.com/v1/forecast"
SITES = {"DP": (42.38603, 1.86639, 1096), "Z3": (42.46605, 1.7785, 2229),
         "Z9": (42.29265, 1.71498, 2145), "ZD": (42.32213, 1.89716, 2478)}
AGES = (48, 96, 168, 336)


def now():
    return datetime.now(UTC)


def fetch(url):
    with urlopen(url, timeout=40) as r:
        if r.geturl().split("/")[2] != url.split("/")[2]:
            raise ValueError("unexpected host")
        data = r.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("oversized response")
    return data


def write(store, key, data):
    store.put(key, data)
    if store.get(key) != data:
        raise ValueError("readback mismatch")
    return sha256(data).hexdigest()


def snapshot(store, instant, get=fetch, clock=now):
    # Fixed UTC boundaries prevent gaps from scheduler jitter.
    day = instant.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    prefix = "alp/staged/v1/" + day.date().isoformat()
    key = prefix + "/receipt.json"
    if store.stat(key):
        receipt = json.loads(store.get(key))
        if sha256(store.get(prefix + "/" + receipt["sha256"] + ".json")).hexdigest() != receipt["sha256"]:
            raise ValueError("corrupt previous snapshot")
        return receipt
    windows = {}
    clauses = []
    for age in AGES:
        end = day - timedelta(hours=age)
        start = end - timedelta(days=1)
        windows[str(age)] = start.date().isoformat()
        clauses.append(f"(data_lectura >= '{start:%Y-%m-%dT00:00:00}' AND data_lectura < '{end:%Y-%m-%dT00:00:00}')")
    where = "codi_estacio in ('DP','Z3','Z9','ZD') AND codi_variable='32' AND (" + " OR ".join(clauses) + ")"
    url = XEMA + "?" + urlencode({"$where": where, "$order": "data_lectura,codi_estacio", "$limit": 1000})
    raw = get(url)
    received = clock()
    if received < instant:
        raise ValueError("invalid clock")
    digest = sha256(raw).hexdigest()
    write(store, prefix + "/" + digest + ".json", raw)
    rows = json.loads(raw)
    if not isinstance(rows, list) or len(rows) >= 1000:
        raise ValueError("invalid or truncated snapshot")
    seen = set()
    for row in rows:
        t = datetime.fromisoformat(row["data_lectura"])
        identity = (row["codi_estacio"], t)
        if (identity in seen or identity[0] not in SITES or t.tzinfo is not None
                or t.date().isoformat() not in windows.values() or t.minute not in (0, 30)
                or t.second or t.microsecond or str(row["codi_variable"]) != "32"):
            raise ValueError("duplicate or out-of-scope XEMA row")
        seen.add(identity)
    receipt = dict(schema="alp-staged/1", received=received.isoformat(), url=url,
                   sha256=digest, days_by_min_age_h=windows, rows=len(rows),
                   expected=768, ledger_eligible=False)
    write(store, key, json.dumps(receipt, sort_keys=True).encode())
    return receipt


def available(meta, cycle, instant):
    if cycle.tzinfo is None or instant.tzinfo is None:
        return False
    keys = ("last_run_initialisation_time", "last_run_availability_time", "last_run_modification_time")
    if not isinstance(meta, dict) or any(type(meta.get(k)) is not int for k in keys):
        return False
    init, publication, modified = (meta[k] for k in keys)
    return (cycle.timestamp() == init and init % 21600 == 0
            and init <= publication <= instant.timestamp() <= init + 18*3600
            and init <= modified <= instant.timestamp())


def profile(store, cycle, site, get=fetch, clock=now):
    """Single explicit cycle, no alias substitution or historical backfill."""
    lat, lon, _ = SITES[site]
    if cycle.tzinfo is None:
        raise ValueError("timezone required")
    cycle = cycle.astimezone(UTC)
    prefix = f"alp/staged/profiles/{cycle:%Y%m%dT%H%M%SZ}/{site}"
    if store.stat(prefix + "/receipt.json"):
        receipt = json.loads(store.get(prefix + "/receipt.json"))
        for name, field in (("profile","sha256"), ("before","before"), ("after","after")):
            if sha256(store.get(prefix+"/"+name+".json")).hexdigest()!=receipt[field]:
                raise ValueError("invalid profile archive")
        return receipt
    if store.stat(prefix + "/profile.json"):
        return {"status":"INCOMPLETE_ARCHIVE","ledger_eligible":False}
    before = get(META)
    meta = json.loads(before)
    start = clock()
    if not available(meta, cycle, start):
        return {"status": "NOT_AVAILABLE", "ledger_eligible": False}
    fields = ["temperature_2m","relative_humidity_2m","dew_point_2m","surface_pressure"]
    fields += [f"{v}_{p}hPa" for p in (1000,925,850,800,750,700,650,600,500)
               for v in ("temperature","relative_humidity","geopotential_height")]
    url = SINGLE + "?" + urlencode(dict(latitude=lat, longitude=lon, elevation="nan",
        cell_selection="nearest", models="ecmwf_ifs025", run=cycle.strftime("%Y-%m-%dT%H:%M"),
        hourly=",".join(fields), timezone="UTC", forecast_days=2))
    pre_hash = write(store,prefix+"/before.json",before)
    raw = get(url)
    received = clock()
    digest = write(store, prefix + "/profile.json", raw)
    after = get(META)
    row = json.loads(raw)
    axis = [(cycle+timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(48)]
    ok = (start <= received and json.loads(after) == meta and row.get("utc_offset_seconds") == 0
          and row.get("hourly", {}).get("time") == axis
          and all(isinstance(row["hourly"].get(k),list) and len(row["hourly"][k])==48
                  for k in ("temperature_2m","surface_pressure")))
    receipt = dict(status="CAPTURED" if ok else "UNKNOWN", cycle=cycle.isoformat(),
                   started=start.isoformat(), received=received.isoformat(), sha256=digest,
                   before=pre_hash,
                   after=write(store,prefix+"/after.json",after),
                   url=url, site=site, ledger_eligible=False, provider_attested=False)
    write(store, prefix+"/receipt.json", json.dumps(receipt,sort_keys=True).encode())
    return receipt


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dest")
    p.add_argument("--gdrive", action="store_true")
    p.add_argument("--cycle")
    p.add_argument("--site", choices=SITES)
    args = p.parse_args()
    if bool(args.cycle) != bool(args.site):
        p.error("cycle and site must be provided together")
    backend = make_store("gdrive" if args.gdrive else "local", args.dest)
    result = (profile(backend, datetime.fromisoformat(args.cycle.replace("Z","+00:00")), args.site)
              if args.cycle else snapshot(backend, now()))
    print(result.get("status", "SNAPSHOT_ARCHIVED"))
