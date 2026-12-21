#!/usr/bin/env python3
"""Bounded public STAC snow discovery, independent of original frozen probe.

The CDSE collections endpoint is paginated (10 default entries per page).
Use documented collection-only free-text q, not an assumed OData/STAC ID mapping.
No raster reads, credentials, raw asset URLs or ledger promotion.
"""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlencode

from geo_obs_catalogue_probe import Probe, STAC, item_summary

PRODUCTS = {"FSC": "fractional snow cover",
            "GFSC": "gap filled fractional snow cover",
            "SWS": "sar wet snow", "WDS": "wet dry snow"}
AOI = "1.50,42.24,2.08,42.68"
INTERVAL = "2026-12-17T00:00:00Z/2026-12-18T00:00:00Z"
SOURCE = "https://documentation.dataspace.copernicus.eu/APIs/STAC.html"


def norm(value):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(value).lower()).split())


def select(collections):
    found = {key: {} for key in PRODUCTS}
    for collection in collections:
        ident = collection.get("id")
        if not isinstance(ident, str) or not ident:
            raise ValueError("invalid collection identity")
        title = norm(collection.get("title", ""))
        identity = norm(ident)
        for key, label in PRODUCTS.items():
            if key == "FSC" and ("gap filled" in title or "gap filled" in identity):
                continue
            if label in title or label in identity:
                row = {"id": ident, "title": collection.get("title"),
                       "license": collection.get("license")}
                if ident in found[key] and found[key][ident] != row:
                    raise ValueError("conflicting duplicate collection")
                found[key][ident] = row
    return {key: list(values.values()) for key, values in found.items()}


def run(probe):
    report = {"schema": "geo-obs-stac-discovery/0.1",
              "source": SOURCE, "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
              "query": "snow", "bbox": AOI, "interval": INTERVAL,
              "observation_class": "metadata_diagnostic", "ledger_eligible": False,
              "status": "INCOMPLETE", "products": {}, "telemetry": probe.telemetry}
    try:
        # q is documented for /collections only. Existing Probe enforces HTTPS
        # host/path, per-response bytes, GET-only pagination and ten pages.
        collections, complete = probe.pages(STAC + "/collections?" + urlencode({"q": "snow"}), "collections")
        report.update(collection_count=len(collections), discovery_complete=complete)
        candidates = select(collections)
        for key, matches in candidates.items():
            row = {"candidates": matches, "status": "UNRESOLVED_COLLECTION", "items": []}
            report["products"][key] = row
            if not complete or len(matches) != 1:
                continue
            params = urlencode({"collections": matches[0]["id"], "bbox": AOI,
                                "datetime": INTERVAL, "limit": 20})
            try:
                items, done = probe.pages(STAC + "/search?" + params, "features")
                if any(x.get("collection") != matches[0]["id"] for x in items):
                    raise ValueError("unexpected item collection")
                row["items"] = [item_summary(x) for x in items]
                row["status"] = ("COMPLETE" if items else "EMPTY") if done else "TRUNCATED"
            except (OSError, ValueError, KeyError) as error:
                row["status"] = "ERROR"
                row["error_type"] = type(error).__name__
        if complete and len(report["products"]) == 4 and all(
            row["status"] in ("COMPLETE", "EMPTY") for row in report["products"].values()
        ):
            report["status"] = "CATALOGUE_COMPLETE"
    except (OSError, ValueError, KeyError) as error:
        report["error_type"] = type(error).__name__
    report["sha256_receipt"] = hashlib.sha256(
        json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    return report


def self_test():
    sample = [{"id": "test-fsc", "title": "Fractional Snow Cover"},
              {"id": "test-gfsc", "title": "Gap-filled Fractional Snow Cover"},
              {"id": "test-sws", "title": "SAR Wet Snow"},
              {"id": "test-wds", "title": "Wet/Dry Snow"}]
    assert all(len(v) == 1 for v in select(sample).values())
    assert select(sample)["FSC"][0]["id"] == "test-fsc"

    class Fake:
        telemetry = []

        def __init__(self, complete):
            self.complete = complete

        def pages(self, url, key):
            if key == "collections":
                assert "?q=snow" in url
                return sample, self.complete
            return [], True

    assert run(Fake(True))["status"] == "CATALOGUE_COMPLETE"
    partial = run(Fake(False))
    assert partial["status"] == "INCOMPLETE"
    assert all(x["status"] == "UNRESOLVED_COLLECTION" for x in partial["products"].values())
    print("STAC targeted discovery, slash normalization and incomplete catalogue gate PASS")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not args.out:
        parser.error("--out required")
    report = run(Probe())
    with args.out.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, allow_nan=False)
        file.write("\n")
    print("STAC targeted discovery:", report["status"])
    return 0 if report["status"] == "CATALOGUE_COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
