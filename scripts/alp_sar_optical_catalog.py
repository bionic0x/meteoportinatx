"""Frozen ALP-SAR candidate dates: metadata-only NASA CMR optical inventory."""
import argparse
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import requests

DATES = ("2026-10-06", "2026-10-18", "2026-10-30", "2026-11-11",
         "2026-11-23", "2026-12-05", "2026-12-17")
PRODUCTS = {"VNP10A1": "002", "MOD10A1": "061", "MYD10A1": "061", "VNP10": "002"}
BBOX = "1.40,42.24,2.15,42.68"
URL = "https://cmr.earthdata.nasa.gov/search/granules.json"


def params(day, product, version):
    end = date.fromisoformat(day) + timedelta(days=1)
    return {"short_name": product, "version": version,
            "temporal": f"{day}T00:00:00Z,{end.isoformat()}T00:00:00Z",
            "bounding_box": BBOX, "page_size": 2000}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    results = []
    with requests.Session() as s:
        for day in DATES:
            for product, version in PRODUCTS.items():
                row = {"date": day, "product": product, "version": version}
                try:
                    r = s.get(URL, params=params(day, product, version), timeout=(20, 90))
                    name = f"{product}_{day}.json"
                    (a.out / name).write_bytes(r.content)
                    row["raw_file"] = name
                    row["http_status"] = r.status_code
                    r.raise_for_status()
                    entries = r.json()["feed"]["entry"]
                    hits = int(r.headers["CMR-Hits"])
                    if hits != len(entries) or hits >= 2000:
                        raise ValueError("incomplete or ambiguous catalog page")
                    row.update(count=hits, status="CATALOGUED" if hits else "NO_MATCH",
                               ids=[e["id"] for e in entries])
                except (requests.RequestException, ValueError, KeyError) as e:
                    row.update(status="UNKNOWN", error=type(e).__name__)
                results.append(row)
                print(day, product, row["status"], row.get("count", ""), flush=True)
    receipt = {"schema": "alp-sar-optical-catalog-v1", "created_utc": datetime.now(timezone.utc).isoformat(),
               "bbox": BBOX, "results": results, "snow_state_verified": False,
               "granules_downloaded": False, "operational": False, "ledger_eligible": False}
    (a.out / "optical_catalog_receipt.json").write_text(json.dumps(receipt, indent=2))
    files = sorted(a.out.glob("*.json"))
    (a.out / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files))
    print("ALP_OPTICAL_CATALOG_ARCHIVED",
          "queries", len(results),
          "unknown", sum(r["status"] == "UNKNOWN" for r in results))


if __name__ == "__main__":
    main()
