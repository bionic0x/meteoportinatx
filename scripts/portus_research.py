#!/usr/bin/env python3
"""Read official THREDDS metadata; stage explicitly permitted data locally.

No imports from the operational engine, no publication, no cloud upload.
A catalog entry is discovery evidence, not an authorization or observation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

HOST = "opendap.puertos.es"
BASE = "https://" + HOST + "/thredds/"
PRODUCTS = {
    "ibiza_tide": "tidegauge_ibi2",
    "formentera_tide": "tidegauge_form",
    "baleares_wave": "wave_regional_bal",
    "ibiza_circulation": "circulation_local_ibs",
    "baleares_harmonie": "atmosphere_regional_harmonie25/BALE",
    "nivmar": "nivmar_large_nivmar",
    "ebro_hf": "radar_local_deltaebro",
}
MAX_CATALOG = 2 * 1024 * 1024
MAX_DATA = 32 * 1024 * 1024
REPO = Path(__file__).resolve().parents[1]


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def checked_url(url, product, service):
    p = urllib.parse.urlsplit(url)
    prefix = "/thredds/" + service + "/" + PRODUCTS[product] + "/"
    if (p.scheme != "https" or p.netloc != HOST or not p.path.startswith(prefix)
            or p.query or p.fragment or "%" in p.path or "\\" in p.path
            or any(part in (".", "..") for part in p.path.split("/"))):
        raise ValueError("URL outside official product and service")
    suffix = "catalog.html" if service == "catalog" else ".nc"
    if not p.path.endswith(suffix):
        raise ValueError("unexpected resource type")
    return url


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("redirect refused; inspect official catalog")


def read_bounded(url, limit):
    opener = urllib.request.build_opener(NoRedirect())
    req = urllib.request.Request(url, headers={
        "User-Agent": "MeteoPortinatx-Research/0.1 (personal scientific research)"
    })
    with opener.open(req, timeout=30) as response:
        if response.geturl() != url:
            raise ValueError("unexpected response URL")
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("response exceeds configured bound")
    return data


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.hrefs.extend(v for k, v in attrs if k == "href" and v)


def discover(product, url=None, fetch=read_bounded):
    url = checked_url(url or BASE + "catalog/" + PRODUCTS[product] + "/catalog.html",
                      product, "catalog")
    raw = fetch(url, MAX_CATALOG)
    parser = Links()
    parser.feed(raw.decode("utf-8", errors="replace"))
    catalogs, datasets = set(), set()
    for href in parser.hrefs:
        candidate = urllib.parse.urljoin(url, href)
        p = urllib.parse.urlsplit(candidate)
        try:
            catalogs.add(checked_url(candidate, product, "catalog"))
            continue
        except ValueError:
            pass
        query = urllib.parse.parse_qs(p.query)
        values = query.get("dataset", [])
        if p.scheme != "https" or p.netloc != HOST or len(values) != 1:
            continue
        dataset = values[0]
        if (dataset.startswith(PRODUCTS[product] + "/") and dataset.endswith(".nc")
                and re.fullmatch(r"[A-Za-z0-9_./-]+", dataset)
                and not any(part in ("", ".", "..") for part in dataset.split("/"))):
            datasets.add(dataset)
    return {
        "status": "CATALOG_METADATA_ONLY" if catalogs or datasets else "UNKNOWN",
        "source": "Puertos del Estado",
        "catalog": url,
        "product": product,
        "retrieved_at": utc_now(),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "catalogs": sorted(catalogs - {url}),
        "dataset_ids": sorted(datasets),
        "data_time": None,
        "permission": "NOT_ESTABLISHED_BY_CATALOG",
    }


def _choose_catalog(links, visited):
    def rank(url):
        parts = urllib.parse.urlsplit(url).path.split("/")
        leaf = parts[-2].lower()
        preferred = leaf in ("latest", "latest-files", "hourly")
        return preferred, leaf
    choices = [url for url in links if url not in visited]
    return max(choices, key=rank) if choices else None


def inspect(product, fetch=read_bounded):
    """Bounded metadata walk, one advertised dataset, never fetch a data array."""
    visited = set()
    catalog = BASE + "catalog/" + PRODUCTS[product] + "/catalog.html"
    result = {"product": product, "status": "UNKNOWN", "data_time": None,
              "permission": "NOT_ESTABLISHED_BY_CATALOG", "catalogs": 0}
    for _ in range(5):
        if not catalog or catalog in visited:
            break
        visited.add(catalog)
        try:
            page = discover(product, catalog, fetch)
        except (OSError, ValueError):
            break
        result["catalogs"] = len(visited)
        if not page["dataset_ids"]:
            catalog = _choose_catalog(page["catalogs"], visited)
            continue
        # A filename order is a reproducible sample choice, NOT freshness.
        dataset = page["dataset_ids"][-1]
        detail_url = catalog + "?" + urllib.parse.urlencode({"dataset": dataset})
        try:
            detail = fetch(detail_url, MAX_CATALOG)
        except (OSError, ValueError):
            break
        links = Links()
        links.feed(detail.decode("utf-8", errors="replace"))
        dods = BASE + "dodsC/" + dataset
        # Require the exact service to be advertised by the provider page.
        advertised = False
        for href in links.hrefs:
            link = urllib.parse.urlsplit(urllib.parse.urljoin(detail_url, href))
            if link.scheme not in ("http", "https") or link.netloc != HOST or link.query or link.fragment:
                continue
            url = urllib.parse.urlunsplit(("https", HOST, link.path, "", ""))
            if url in (dods, dods + ".html"):
                advertised = True
                break
        result.update(status="DATASET_METADATA_ONLY", dataset=dataset,
                      catalog_sha256=page["sha256"],
                      detail_sha256=hashlib.sha256(detail).hexdigest(),
                      opendap_advertised=advertised)
        if not advertised:
            return result
        checked_url(dods, product, "dodsC")
        try:
            dds = fetch(dods + ".dds", MAX_CATALOG)
            das = fetch(dods + ".das", MAX_CATALOG)
        except (OSError, ValueError):
            return result
        descriptor = dds.decode("utf-8", errors="replace")
        attributes = das.decode("utf-8", errors="replace")
        if not descriptor.lstrip().startswith("Dataset {") or not attributes.lstrip().startswith("Attributes {"):
            return result
        variables = sorted(set(re.findall(
            r"(?m)^\s*(?:Byte|Int16|UInt16|Int32|UInt32|Float32|Float64|String|Url)\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:\[|;)",
            descriptor)))
        if not variables:
            return result
        result.update(status="DESCRIPTORS_VERIFIED", variables=variables,
                      dds_sha256=hashlib.sha256(dds).hexdigest(),
                      das_sha256=hashlib.sha256(das).hexdigest(),
                      attribute_keys_present=sorted(k for k in ("units", "standard_name", "calendar",
                          "flag_values", "flag_meanings", "_FillValue", "missing_value",
                          "time_coverage_start", "time_coverage_end", "geospatial_lat_min",
                          "geospatial_lon_min", "vertical_datum", "license")
                          if re.search(r"\b" + re.escape(k) + r"\b", attributes)))
        return result
    return result


def private_root(path):
    if any(os.environ.get(k) for k in ("CI", "GITHUB_ACTIONS", "RENDER")):
        raise ValueError("private acquisition is not allowed in CI or Render")
    root = Path(path).expanduser().resolve()
    if root == REPO or REPO in root.parents:
        raise ValueError("private root must be outside repository")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.stat().st_mode & 0o077:
        raise ValueError("private root must not be accessible to group or others")
    return root


def validate_grant(grant, product, url):
    # Local operator attestation, not a legal decision by the program.
    if (grant.get("product") != product or grant.get("url") != url
            or grant.get("purpose") != "personal_noncommercial_research"
            or grant.get("storage") != "local_private_only"
            or grant.get("automated_access") is not True
            or not isinstance(grant.get("evidence"), str)
            or not grant["evidence"].strip()):
        raise ValueError("no matching documented permission")
    expires = datetime.fromisoformat(grant["expires_at"].replace("Z", "+00:00"))
    if expires.tzinfo is None or expires <= datetime.now(timezone.utc):
        raise ValueError("permission expired or missing timezone")


def write_once(path, data):
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        if path.is_symlink() or path.read_bytes() != data:
            raise ValueError("private archive conflict") from None
        return
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def acquire(product, url, grant_path, root_path, fetch=read_bounded):
    url = checked_url(url, product, "fileServer")
    root = private_root(root_path)
    grant = json.loads(Path(grant_path).read_text(encoding="utf-8"))
    validate_grant(grant, product, url)
    raw = fetch(url, MAX_DATA)
    if not raw.startswith((b"CDF\x01", b"CDF\x02", b"CDF\x05", b"\x89HDF\r\n\x1a\n")):
        raise ValueError("response is not recognized NetCDF/HDF5")
    digest = hashlib.sha256(raw).hexdigest()
    write_once(root / (digest + ".nc"), raw)
    # Each retrieval gets a separate receipt, even for identical bytes.
    record = {
        "source": "Puertos del Estado",
        "product": product,
        "url": url,
        "sha256": digest,
        "size": len(raw),
        "retrieved_at": utc_now(),
        "data_time": None,
        "qc": "UNKNOWN",
        "storage": "LOCAL_PRIVATE_ONLY",
        "permission_evidence": grant["evidence"],
    }
    receipt = (json.dumps(record, sort_keys=True) + "\n").encode()
    write_once(root / (hashlib.sha256(receipt).hexdigest() + ".json"), receipt)
    return {"status": "PRIVATE_BYTES_CAPTURED_UNVALIDATED", "size": len(raw)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    probe = subs.add_parser("discover")
    probe.add_argument("product", choices=PRODUCTS)
    probe.add_argument("--url")
    metadata = subs.add_parser("inspect")
    metadata.add_argument("product", choices=PRODUCTS)
    get = subs.add_parser("acquire")
    get.add_argument("product", choices=PRODUCTS)
    get.add_argument("--url", required=True)
    get.add_argument("--grant", required=True)
    get.add_argument("--private-root", required=True)
    args = parser.parse_args()
    try:
        if args.command == "discover":
            result = discover(args.product, args.url)
        elif args.command == "inspect":
            result = inspect(args.product)
        else:
            result = acquire(args.product, args.url, args.grant, args.private_root)
    except (OSError, ValueError, KeyError, TypeError):
        print(json.dumps({"status": "UNKNOWN", "reason": "access_or_validation_failed"}))
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["status"] != "UNKNOWN" else 2


if __name__ == "__main__":
    sys.exit(main())
