"""Bounded native public acquisition for XEMA and satellite discovery; never a live hazard flag."""
import argparse
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import alp_xema
import geo_obs_satellite_catalogue as sat

CMR = "https://cmr.earthdata.nasa.gov/search"
PRODUCTS = {
    "viirs_snow": ("VNP10A1", "2", "alp"),
    "modis_albedo": ("MCD43A3", "061", "alp"),
    "imerg_final": ("GPM_3IMERGHH", "07", "alice"),
    "imerg_late": ("GPM_3IMERGHHL", "07", "alice"),
    "smap_l4": ("SPL4SMGP", "008", "alice"),
}
DOMAINS = {"alice": (1.0, 38.7, 2.0, 39.5), "alp": (1.1, 42.0, 2.9, 43.1)}
LIMIT = 100
RESERVE = 1_000_000_000
MAX_ORIGINAL = 16 * 1024**2
MAX_BUNDLE = 128 * 1024**2


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def utc(t):
    if t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("aware clock required")
    return t.astimezone(timezone.utc)


def iso(t):
    return utc(t).strftime("%Y-%m-%dT%H:%M:%SZ")


def windows(end, hours=48, step=6):
    if not (1 <= step <= 6 and step <= hours <= 48 and hours % step == 0):
        raise ValueError("invalid bounded window")
    end = utc(end)
    start = end - timedelta(hours=hours)
    for i in range(0, hours, step):
        yield start + timedelta(hours=i), start + timedelta(hours=i+step)


def xema_params(start, end):
    # Floating provider labels; no UTC assertion until source timezone is independently verified.
    fmt = "%Y-%m-%dT%H:%M:%S"
    a, b = utc(start).strftime(fmt), utc(end).strftime(fmt)
    return {"$where": f"codi_estacio in ('DP','Z3','Z9') AND data_lectura >= '{a}' AND data_lectura < '{b}'",
            "$order": "data_lectura,codi_estacio,codi_variable",
            "$limit": str(alp_xema.LIMIT)}


def xema_capture(root, end, hours=48, fetch=alp_xema.fetch):
    reports, seen = [], set()
    for i, (start, stop) in enumerate(windows(end, hours)):
        params = xema_params(start, stop)
        raw, _ = fetch("nzvn-apee", params)
        name = f"xema-{i:02d}.json"
        write_original(root, name, raw)
        rows = alp_xema.normalize(raw)
        lo, hi = start.replace(tzinfo=None), stop.replace(tzinfo=None)
        counts = {k: {"rows": 0, "validated": 0} for k in alp_xema.STATIONS}
        for row in rows:
            label = datetime.fromisoformat(row["source_timestamp"].replace("Z", "+00:00")).replace(tzinfo=None)
            if not lo <= label < hi:
                raise ValueError("row outside requested source-label window")
            key = (row["station_id"], row["variable_code"], label)
            if key in seen:
                raise ValueError("duplicate observation across windows")
            seen.add(key)
            counts[row["station_id"]]["rows"] += 1
            counts[row["station_id"]]["validated"] += int(row["validated"])
        reports.append({"source_label_start": lo.isoformat(), "source_label_end_exclusive": hi.isoformat(),
                        "file": name, "counts": counts, "rows": len(rows)})
    meta, _ = fetch("4fb2-n3yi", {"$limit": "1000"})
    write_original(root, "xema-variables.json", meta)
    metadata = json.loads(meta)
    if not isinstance(metadata, list) or not 0 < len(metadata) < 1000:
        raise ValueError("invalid or truncated variable catalogue")
    totals = {k: sum(w["counts"][k]["rows"] for w in reports) for k in alp_xema.STATIONS}
    # Presence is not temporal completeness: no implicit pairing or interpolation.
    return {"state": "SOURCE_ROWS_PRESENT" if all(totals.values()) else "PARTIAL_OR_EMPTY",
            "source": "XEMA nzvn-apee / 4fb2-n3yi", "timestamp_semantics": "SOURCE_LABEL_INTERVAL_START_ZONE_UNVERIFIED",
            "station_rows": totals, "windows": reports, "temporal_completeness": "UNKNOWN"}


def write_original(root, name, raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_ORIGINAL:
        raise ValueError("invalid original size")
    with (root / name).open("xb") as f:
        f.write(raw)


def cmr_url(kind, params):
    if kind not in ("collections", "granules"):
        raise ValueError("invalid catalogue type")
    return f"{CMR}/{kind}.umm_json?" + urlencode(params)


def page(raw):
    d = json.loads(raw, object_pairs_hook=sat.unique_object)
    hits, items = d["hits"], d["items"]
    if type(hits) is not int or not isinstance(items, list) or not 0 <= len(items) <= min(hits, LIMIT):
        raise ValueError("invalid CMR page")
    if hits > 0 and not items:
        raise ValueError("inconsistent CMR page")
    return hits, items


IMERG_COLLECTION = "C2723754847-GES_DISC"
IMERG_LATE_COLLECTION = "C2723754845-GES_DISC"
IMERG_COLLECTIONS = {"imerg_final": IMERG_COLLECTION, "imerg_late": IMERG_LATE_COLLECTION}


def imerg_slots(items, day):
    start = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
    expected = {start + timedelta(minutes=30*i) for i in range(48)}
    seen = set()
    for item in items:
        interval = item["umm"]["TemporalExtent"]["RangeDateTime"]
        a = utc(datetime.fromisoformat(interval["BeginningDateTime"].replace("Z", "+00:00")))
        b = utc(datetime.fromisoformat(interval["EndingDateTime"].replace("Z", "+00:00")))
        if a not in expected or a in seen or not 1799 <= (b-a).total_seconds() <= 1800:
            raise ValueError("IMERG temporal support or duplicate slot")
        seen.add(a)
    return {"expected_slots": 48, "catalogue_slots": len(seen),
            "missing_slots_utc": [iso(x) for x in sorted(expected-seen)],
            "catalogue_daily_support_complete": seen == expected}


def nasa_discover(root, product, fetch=sat.get):
    name, version, domain = PRODUCTS[product]
    # Historical reference days are fixed to separate discovery from live latency.
    day = "2025-10-12" if domain == "alice" else "2025-03-01"
    # V07 Final terminates on 2025-09-30; use a positive control before cutoff.
    if product == "imerg_final":
        day = "2025-09-29"
    raw = fetch(cmr_url("collections", {"short_name": name, "version": version, "page_size": LIMIT}))
    write_original(root, product + "-collections.json", raw)
    hits, items = page(raw)
    if hits != len(items):
        return {"state": "PARTIAL_COLLECTION_PAGE", "reported_hits": hits}
    matches = []
    for item in items:
        umm, meta = item["umm"], item["meta"]
        ident = meta["concept-id"]
        if (umm["ShortName"] != name or umm["Version"] != version
                or not re.fullmatch(r"C\d+-[A-Za-z0-9_]+", ident)):
            raise ValueError("unexpected collection identity")
        matches.append(ident)
    if len(matches) != 1:
        return {"state": "COLLECTION_UNRESOLVED", "candidates": matches}
    cid = matches[0]
    params = {"collection_concept_id": cid,
              "temporal": f"{day}T00:00:00Z,{day}T23:59:59Z", "page_size": LIMIT}
    if product in IMERG_COLLECTIONS:
        if cid != IMERG_COLLECTIONS[product]:
            raise ValueError("unexpected IMERG collection")
        # Global granules: temporal search, crop on actual native grid later.
    else:
        params["bounding_box"] = ",".join(map(str, DOMAINS[domain]))
    raw = fetch(cmr_url("granules", params))
    write_original(root, product + "-granules.json", raw)
    hits, items = page(raw)
    ids = []
    for item in items:
        meta = item["meta"]
        ident = meta["concept-id"]
        if meta["collection-concept-id"] != cid or not re.fullmatch(r"G\d+-[A-Za-z0-9_]+", ident):
            raise ValueError("unexpected granule identity")
        ids.append(ident)
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate granules")
    state = ("NO_MATCHES" if not hits else "CATALOGUE_CANDIDATES_ONLY" if hits == len(ids)
             else "PARTIAL_GRANULE_PAGE")
    report = {"state": state, "collection": cid, "short_name": name, "version": version,
              "domain": domain, "reference_day": day, "reported_hits": hits,
              "returned": len(ids), "granule_ids": ids, "native_coverage_verified": False}
    if product in IMERG_COLLECTIONS:
        report.update(imerg_slots(items, day))
        report["run_class"] = "FINAL" if product == "imerg_final" else "LATE"
        report["scientific_role"] = "PRE_CUTOFF_CONTROL" if product == "imerg_final" else "ALICE_CANDIDATE_NOT_FINAL"
        report["query_scope"] = "GLOBAL_TEMPORAL_ONLY"
        report["catalogue_daily_support_complete"] &= hits == len(ids)
        if not report["catalogue_daily_support_complete"]:
            report["state"] = "IMERG_CATALOGUE_INCOMPLETE"
    return report


def files_manifest(root):
    files = {}
    total = 0
    for p in sorted(root.iterdir()):
        if not p.is_file() or p.is_symlink() or p.name == "receipt.json":
            raise ValueError("unexpected archive object")
        raw = p.read_bytes()
        total += len(raw)
        if len(raw) > MAX_ORIGINAL or total > MAX_BUNDLE:
            raise ValueError("archive size cap")
        files[p.name] = {"sha256": sha(raw), "bytes": len(raw)}
    return files


def persist(store, root, report):
    from archive_store import check_quota
    files = report["originals"]
    if files_manifest(root) != files:
        raise ValueError("local originals changed")
    payload = encode(report)
    prefix = "providers/native/v1/" + sha(payload)
    if check_quota(store.quota(), sum(x["bytes"] for x in files.values()) + len(payload) + RESERVE) is not True:
        raise RuntimeError("archive quota unknown or insufficient")
    for name in sorted(files):
        raw = (root / name).read_bytes()
        path = prefix + "/" + name
        store.put(path, raw)
        if store.get(path) != raw:
            raise RuntimeError("original readback mismatch")
    path = prefix + "/receipt.json"
    store.put(path, payload)
    if store.get(path) != payload:
        raise RuntimeError("receipt readback mismatch")
    return prefix


def run(root, end, hours=48, xfetch=alp_xema.fetch, nfetch=sat.get):
    report = {"schema": "meteo-native-public/1", "retrieved_utc": iso(datetime.now(timezone.utc)),
              "sources": {}, "operational": False, "ledger_eligible": False}
    actions = [("xema", lambda: xema_capture(root, end, hours, xfetch))]
    actions += [(p, lambda p=p: nasa_discover(root, p, nfetch)) for p in PRODUCTS]
    for name, action in actions:
        try:
            report["sources"][name] = action()
        except Exception as exc:
            report["sources"][name] = {"state": "UNKNOWN", "error_type": type(exc).__name__}
    report["originals"] = files_manifest(root)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--archive", action="store_true")
    parser.add_argument("--historical-smoke", action="store_true")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.archive and (os.environ.get("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
            or os.environ.get("GITHUB_REF") != "refs/heads/release/0.8.0-dev"
            or os.environ.get("GITHUB_EVENT_NAME") not in ("push", "workflow_dispatch")
            or os.environ.get("GDRIVE_FOLDER_ID") != "1D7toYWSe_ta-45Y8OCv1SN2RvDLopO1w"):
        raise SystemExit("authenticated archive restricted to approved release and folder")
    end = (datetime(2025, 3, 2, tzinfo=timezone.utc) if args.historical_smoke else
           datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=2))
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        report = run(root, end, hours=6 if args.historical_smoke else 48)
        result = {"capture": report, "drive_readback_verified": False}
        if args.archive:
            from archive_store import GDriveStore
            try:
                with tempfile.TemporaryDirectory() as state:
                    result["archive_path"] = persist(GDriveStore(state_dir=state), root, report)
                result["drive_readback_verified"] = True
            except Exception as exc:
                result["archive_error_type"] = type(exc).__name__
        args.out.write_bytes(encode(result))
    # Receipt describes individual outcomes. A probe with no usable source must fail.
    states = [x["state"] for x in report["sources"].values()]
    print(json.dumps({"states": states, "drive_readback_verified": result["drive_readback_verified"]}))
    imerg_ok = all(report["sources"][name].get("catalogue_daily_support_complete", False)
                   for name in IMERG_COLLECTIONS)
    return int(all(s == "UNKNOWN" for s in states) or
               (args.historical_smoke and not imerg_ok) or
               (args.archive and not result["drive_readback_verified"]))


if __name__ == "__main__":
    raise SystemExit(main())
