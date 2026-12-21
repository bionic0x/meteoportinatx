"""Metadata-only CMR diagnostics for the frozen ALP-SAR dates.

Use explicit NSIDC collection concept IDs, preserve raw responses and
distinguish empty queries from provider failures. No credentials/downloads.
"""
import argparse
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import requests

DATES = ("2026-10-06", "2026-10-18", "2026-10-30", "2026-11-11",
         "2026-11-23", "2026-12-05", "2026-12-17")
COLLECTIONS = {
    "VNP10A1": ("C3173441659-NSIDC_CPRD", 2),
    "MOD10A1": ("C2565093311-NSIDC_CPRD", 61),
    "MYD10A1": ("C3091256524-NSIDC_CPRD", 61),
    "VNP10": ("C3173404788-NSIDC_CPRD", 2),
}
BASE = "https://cmr.earthdata.nasa.gov/search"
BBOX = "1.40,42.24,2.15,42.68"
CONTROL = "2024-02-01"


def granule_params(cid, day, mode):
    d = date.fromisoformat(day)
    p = {"collection_concept_id": cid, "page_size": 2000,
         "temporal": f"{d}T00:00:00Z,{d + timedelta(days=1)}T00:00:00Z"}
    if mode == "bbox":
        p["bounding_box"] = BBOX
    elif mode == "tile":
        p["readable_granule_name[]"] = f"*.A{d:%Y%j}.h18v04.*"
        p["options[readable_granule_name][pattern]"] = "true"
    else:
        raise ValueError("unknown query mode")
    return p


def query(session, out, stem, endpoint, params):
    row = {"query": stem, "params": params}
    try:
        r = session.get(f"{BASE}/{endpoint}.json", params=params, timeout=(15, 60))
        filename = stem + ".json"
        (out / filename).write_bytes(r.content)
        row.update(raw_file=filename, http_status=r.status_code)
        r.raise_for_status()
        entries = r.json()["feed"]["entry"]
        hits = int(r.headers["CMR-Hits"])
        if hits != len(entries) or len({e["id"] for e in entries}) != hits:
            raise ValueError("incomplete or duplicate results")
        row.update(count=hits, status="CATALOGUED" if hits else "NO_MATCH",
                   ids=[e["id"] for e in entries])
        return row, entries
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        row.update(status="UNKNOWN", error=type(exc).__name__)
        return row, []


def collection_matches(entries, product, cid, version):
    if len(entries) != 1:
        return False
    e = entries[0]
    try:
        return (e["id"] == cid and e["short_name"] == product
                and int(str(e["version_id"])) == version)
    except (KeyError, ValueError, TypeError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    records = []
    with requests.Session() as s:
        for product, (cid, version) in COLLECTIONS.items():
            meta, entries = query(s, a.out, f"{product}_collection", "collections",
                                  {"concept_id": cid, "page_size": 20})
            verified = collection_matches(entries, product, cid, version)
            meta["collection_verified"] = verified
            records.append(meta)
            if not verified:
                print(product, "COLLECTION_UNKNOWN", flush=True)
                continue
            for day in (CONTROL,) + DATES:
                row, _ = query(s, a.out, f"{product}_{day}_bbox", "granules",
                               granule_params(cid, day, "bbox"))
                row.update(product=product, date=day, historical_control=day == CONTROL)
                records.append(row)
                print(product, day, "bbox", row["status"], row.get("count"), flush=True)
                if row["status"] == "NO_MATCH" and product.endswith("A1"):
                    fallback, _ = query(s, a.out, f"{product}_{day}_tile", "granules",
                                        granule_params(cid, day, "tile"))
                    fallback.update(product=product, date=day, historical_control=day == CONTROL)
                    records.append(fallback)
                    print(product, day, "tile", fallback["status"], fallback.get("count"), flush=True)
    receipt = {"schema": "alp-sar-optical-catalog-v2",
               "created_utc": datetime.now(timezone.utc).isoformat(),
               "bbox": BBOX, "candidate_tile": "h18v04", "results": records,
               "granules_downloaded": False, "snow_state_verified": False,
               "operational": False, "ledger_eligible": False}
    (a.out / "optical_catalog_v2_receipt.json").write_text(json.dumps(receipt, indent=2))
    (a.out / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
        for p in sorted(a.out.glob("*.json"))))
    print("ALP_OPTICAL_V2_ARCHIVED", len(records))


if __name__ == "__main__":
    main()
