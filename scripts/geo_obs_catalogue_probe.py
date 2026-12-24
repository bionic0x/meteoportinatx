#!/usr/bin/env python3
"""Bounded manual GEO-OBS-01 catalogue probe. No raster downloads or jobs."""
import argparse
import datetime as dt
import hashlib
import json
import pathlib
import time
import urllib.error
import urllib.parse
import urllib.request

STAC = "https://stac.dataspace.copernicus.eu/v1"
OPENEO = "https://openeo.dataspace.copernicus.eu"
# Provisional discovery envelopes (lon, lat, lon, lat); not verified sector polygons.
AOIS = {"alp2500": [1.84, 42.28, 2.02, 42.38],
        "grandvalira": [1.58, 42.49, 1.80, 42.61]}
PRODUCTS = {"FSC": "fractional snow cover",
            "GFSC": "gap-filled fractional snow cover",
            "SWS": "sar wet snow", "WDS": "wet/dry snow"}
MAX_BYTES = 16 * 1024 * 1024
MAX_PAGES = 10

def iso(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")

def normalized(value):
    return " ".join(value.lower().replace("_", " ").replace("-", " ").split())

def match_collections(collections):
    found = {p: [] for p in PRODUCTS}
    for c in collections:
        title = normalized(str(c.get("title", "")))
        ident = normalized(str(c.get("id", "")))
        for p, label in PRODUCTS.items():
            label = normalized(label)
            if p == "FSC" and ("gap filled" in title or "gap filled" in ident):
                continue
            if label in title or label in ident:
                found[p].append({"id": c["id"], "title": c.get("title"),
                                 "license": c.get("license")})
    return found

def item_summary(item):
    p = item.get("properties", {})
    direction = str(p.get("sat:orbit_state", "")).lower()
    return {"id": item.get("id"), "collection": item.get("collection"),
            "catalogue_datetime": p.get("datetime"),
            "start_datetime": p.get("start_datetime"),
            "end_datetime": p.get("end_datetime"),
            "created": p.get("created"), "published": p.get("published"),
            "catalogue_cloud_pct": p.get("eo:cloud_cover"),
            "cloud_scope": "catalogue_item_not_sector" if p.get("eo:cloud_cover") is not None else "unknown",
            "orbit_direction": {"ascending": "ASC", "descending": "DESC"}.get(direction, "UNKNOWN"),
            "orbit_metadata_field": "sat:orbit_state" if direction in ("ascending", "descending") else None,
            "relative_orbit": p.get("sat:relative_orbit"),
            "asset_keys": sorted(item.get("assets", {})),
            "source_raster_sha256": None,
            "sector_cloud_pct": None, "sector_valid_coverage_pct": None}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirect blocked", headers, fp)

class Probe:
    def __init__(self):
        self.telemetry = []
        self.opener = urllib.request.build_opener(NoRedirect())

    def get(self, url):
        if not url.startswith(STAC + "/"):
            raise ValueError("Non-CDSE STAC pagination URL")
        started = time.monotonic()
        row = {"path": urllib.parse.urlsplit(url).path, "http_status": None,
               "bytes": 0, "sha256_metadata_response": None, "retry_after": None,
               "rate_limit_headers": {}}
        try:
            request = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": "MeteoPortinatx-GEO-OBS/0.1"})
            with self.opener.open(request, timeout=20) as response:
                row["http_status"] = response.status
                row["rate_limit_headers"] = {k: v for k, v in response.headers.items()
                                             if "ratelimit" in k.lower() or "rate-limit" in k.lower()}
                payload = response.read(MAX_BYTES + 1)
                row["bytes"] = len(payload)
                if len(payload) > MAX_BYTES:
                    raise ValueError("Metadata response too large")
                row["sha256_metadata_response"] = hashlib.sha256(payload).hexdigest()
                return json.loads(payload)
        except urllib.error.HTTPError as error:
            row["http_status"] = error.code
            row["retry_after"] = error.headers.get("Retry-After")
            raise
        finally:
            row["elapsed_ms"] = round((time.monotonic() - started) * 1000)
            self.telemetry.append(row)

    def pages(self, url, key):
        results = []
        seen = set()
        for _ in range(MAX_PAGES):
            if url in seen:
                raise ValueError("Pagination loop")
            seen.add(url)
            data = self.get(url)
            if not isinstance(data.get(key), list):
                raise ValueError("Invalid catalogue response")
            results.extend(data[key])
            links = [x for x in data.get("links", []) if x.get("rel") == "next"]
            if not links:
                return results, True
            link = links[0]
            if link.get("method", "GET").upper() != "GET" or link.get("body"):
                return results, False
            url = urllib.parse.urljoin(url, link["href"])
        return results, False

def openeo_probe(authenticate):
    if not authenticate:
        return {"status": "NOT_REQUESTED", "processing_quota": "UNKNOWN"}
    try:
        import openeo
        connection = openeo.connect(OPENEO)
        connection.authenticate_oidc()
        # /me verifies the authenticated session; never serialize account data.
        connection.describe_account()
        collections = connection.list_collections()
        return {"status": "AUTHENTICATED_METADATA_ONLY",
                "collections": match_collections(collections),
                "processing_quota": "UNKNOWN", "processing_jobs": 0}
    except Exception as error:
        return {"status": "FAILED", "error_type": type(error).__name__,
                "processing_quota": "UNKNOWN"}


# P2 public metadata only. No account data, jobs, raster reads or credit claim.
P2_COLLECTIONS = ("SENTINEL2_L2A", "SENTINEL3_SLSTR_L2_LST")
P2_API = OPENEO + "/openeo/1.2"
P2_MAX_BYTES = 2 * 1024 * 1024

def p2_collection_summary(metadata, expected):
    if not isinstance(metadata, dict) or metadata.get("id") != expected:
        raise ValueError("Unexpected collection identity")
    dimensions = metadata.get("cube:dimensions", {})
    bands = dimensions.get("bands", {}).get("values", [])
    if not isinstance(bands, list) or not all(isinstance(b, str) for b in bands):
        raise ValueError("Unexpected band metadata")
    if len(set(bands)) != len(bands):
        raise ValueError("Duplicate band identifiers")
    return {"id": expected, "bands": bands,
            "dimensions": sorted(dimensions),
            "temporal_extent": dimensions.get("t", {}).get("extent"),
            "license": metadata.get("license"),
            "version": metadata.get("version"),
            "required_s2_bands_present": (
                {"B03", "B11", "SCL"} <= set(bands)
                if expected == "SENTINEL2_L2A" else None),
            "lst_units_and_qa_verified": False}

def p2_metadata_probe():
    opener = urllib.request.build_opener(NoRedirect())
    rows = []
    for ident in P2_COLLECTIONS:
        row = {"id": ident, "status": "UNVERIFIED", "http_status": None,
               "bytes": 0, "sha256_metadata_response": None,
               "retry_after": None}
        started = time.monotonic()
        try:
            request = urllib.request.Request(P2_API + "/collections/" + ident,
                       headers={"Accept": "application/json",
                                "User-Agent": "MeteoPortinatx-GEO-OBS-P2/0.1"})
            with opener.open(request, timeout=20) as response:
                row["http_status"] = response.status
                if response.status != 200:
                    raise ValueError("Unexpected status")
                payload = response.read(P2_MAX_BYTES + 1)
                row["bytes"] = len(payload)
                if len(payload) > P2_MAX_BYTES:
                    raise ValueError("Metadata response too large")
                row["sha256_metadata_response"] = hashlib.sha256(payload).hexdigest()
                row["metadata"] = p2_collection_summary(json.loads(payload), ident)
                row["status"] = "IDENTITY_VERIFIED"
        except urllib.error.HTTPError as error:
            row["http_status"] = error.code
            row["retry_after"] = error.headers.get("Retry-After")
            row["error_type"] = type(error).__name__
        except (OSError, ValueError, TypeError, AttributeError) as error:
            row["error_type"] = type(error).__name__
        finally:
            row["elapsed_ms"] = round((time.monotonic() - started) * 1000)
            rows.append(row)
        if row["http_status"] == 429:
            break
    report = {"schema": "geo-obs-openeo-p2-metadata/0.1",
              "generated_utc": iso(dt.datetime.now(dt.timezone.utc)),
              "endpoint": P2_API, "collections": rows,
              "status": ("METADATA_IDENTITIES_VERIFIED" if len(rows) == len(P2_COLLECTIONS)
                         and all(r["status"] == "IDENTITY_VERIFIED" for r in rows)
                         else "PARTIAL_OR_UNVERIFIED"),
              "authenticated": False, "processing_jobs": 0,
              "processing_quota": "UNKNOWN", "raster_access": "NOT_TESTED",
              "ledger_eligible": False}
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False, allow_nan=False).encode("utf-8")
    report["sha256_receipt"] = hashlib.sha256(canonical).hexdigest()
    return report

def run(start, end, authenticate=False):
    probe = Probe()
    report = {"schema": "geo-obs-catalogue-probe/0.1", "generated_utc": iso(dt.datetime.now(dt.timezone.utc)),
              "start_utc": iso(start), "end_utc": iso(end), "aoi_bbox_wgs84": AOIS,
              "aoi_status": "PROVISIONAL_DISCOVERY_ENVELOPES", "raster_access": "NOT_TESTED",
              "queries": [], "status": "INCOMPLETE", "openeo": {"status": "NOT_REQUESTED"},
              "telemetry": probe.telemetry}
    try:
        collections, complete = probe.pages(STAC + "/collections", "collections")
        report["collection_discovery_complete"] = complete
        report["collections"] = match_collections(collections)
        for area, bbox in AOIS.items():
            for product, candidates in report["collections"].items():
                row = {"area": area, "product": product, "status": "UNRESOLVED_COLLECTION", "items": []}
                report["queries"].append(row)
                if len(candidates) != 1:
                    continue
                params = urllib.parse.urlencode({"collections": candidates[0]["id"],
                         "bbox": ",".join(map(str, bbox)),
                         "datetime": iso(start) + "/" + iso(end), "limit": 100})
                items, all_pages = probe.pages(STAC + "/search?" + params, "features")
                row["items"] = [item_summary(x) for x in items]
                row["status"] = ("COMPLETE" if items else "EMPTY") if all_pages else "TRUNCATED"
        report["status"] = "CATALOGUE_COMPLETE" if complete and all(
            row["status"] in ("COMPLETE", "EMPTY") for row in report["queries"]) else "INCOMPLETE"
    except (OSError, ValueError, KeyError) as error:
        report["error_type"] = type(error).__name__
        report["status"] = "FAILED_OR_PARTIAL"
    report["openeo"] = openeo_probe(authenticate)
    return report

def self_test():
    assert match_collections([{"id": "gfsc", "title": "Gap-filled Fractional Snow Cover"}])["FSC"] == []
    assert match_collections([{"id": "fsc", "title": "Fractional Snow Cover"}])["FSC"][0]["id"] == "fsc"
    missing = item_summary({"id": "example", "properties": {"datetime": "2026-12-19T06:00:00Z"}})
    assert missing["orbit_direction"] == "UNKNOWN" and missing["sector_cloud_pct"] is None
    known = item_summary({"properties": {"sat:orbit_state": "ascending", "eo:cloud_cover": 0}})
    assert known["orbit_direction"] == "ASC" and known["catalogue_cloud_pct"] == 0
    assert known["source_raster_sha256"] is None
    s2 = {"id": P2_COLLECTIONS[0], "cube:dimensions":
          {"bands": {"values": ["B03", "B11", "SCL"]}}}
    assert p2_collection_summary(s2, P2_COLLECTIONS[0])["required_s2_bands_present"]
    assert not p2_collection_summary(s2, P2_COLLECTIONS[0])["lst_units_and_qa_verified"]
    for invalid in ({"id": "wrong"}, {"id": P2_COLLECTIONS[0],
                    "cube:dimensions": {"bands": {"values": ["B03", "B03"]}}}):
        try:
            p2_collection_summary(invalid, P2_COLLECTIONS[0])
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid collection metadata accepted")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end", type=dt.date.fromisoformat, help="Exclusive UTC date boundary; default current instant")
    parser.add_argument("--output", type=pathlib.Path)
    parser.add_argument("--authenticate-openeo", action="store_true", help="Manual OIDC login; no processing jobs")
    parser.add_argument("--openeo-p2-metadata", action="store_true",
                        help="Public exact S2/LST metadata only; no jobs or authentication")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("Synthetic catalogue assertions passed")
        return 0
    if not args.output:
        parser.error("--output is required")
    if args.openeo_p2_metadata:
        if args.authenticate_openeo or args.end:
            parser.error("--openeo-p2-metadata is independent of snow inventory and authentication")
        report = p2_metadata_probe()
        with args.output.open("x", encoding="utf-8") as file:
            json.dump(report, file, indent=2, allow_nan=False)
            file.write("\n")
        return 0 if report["status"] == "METADATA_IDENTITIES_VERIFIED" else 2
    end = dt.datetime.combine(args.end, dt.time.min, dt.timezone.utc) if args.end else dt.datetime.now(dt.timezone.utc)
    report = run(end - dt.timedelta(days=14), end, args.authenticate_openeo)
    # Exclusive create protects original report from accidental overwrite.
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, allow_nan=False)
        file.write("\n")
    return 0 if (report["status"] == "CATALOGUE_COMPLETE" and
                 (not args.authenticate_openeo or report["openeo"]["status"] == "AUTHENTICATED_METADATA_ONLY")) else 2

if __name__ == "__main__":
    raise SystemExit(main())
