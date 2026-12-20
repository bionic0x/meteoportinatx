#!/usr/bin/env python3
"""SOCIB public catalogue-only probe; no NetCDF or OPeNDAP field requests."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT = "https://thredds.socib.es/thredds/catalog/operational_models/oceanographical/"
SOURCES = {
    "wmop": ("hydrodynamics/model_run_aggregation/wmop_surface/files/", r"roms_wmop_surface_(\d{8})\.nc"),
    "sapo": ("wave/model_run_aggregation/sapo_pitiuses/files/", r"sapo_pitiuses_swan_(\d{14})\.nc"),
}
MONTH = "2026/12/"
CAP = 1024 * 1024
NS = "{http://www.unidata.ucar.edu/namespaces/thredds/InvCatalog/v1.0}"


def utc_now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def parse(raw, source):
    if len(raw) > CAP or re.search(br"<!\s*(DOCTYPE|ENTITY)", raw, re.I):
        raise ValueError("unacceptable XML")
    root = ET.fromstring(raw)
    if root.tag != NS + "catalog":
        raise ValueError("not a THREDDS catalogue")
    prefix, pattern = SOURCES[source]
    prefix = "operational_models/oceanographical/" + prefix + MONTH
    candidates = {}
    for d in root.iter(NS + "dataset"):
        path = d.attrib.get("urlPath", "")
        if not path.startswith(prefix):
            continue
        name = path[len(prefix):]
        match = re.fullmatch(pattern, name)
        if not match:
            continue
        stamp = match.group(1)
        fmt = "%Y%m%d" if source == "wmop" else "%Y%m%d%H%M%S"
        date = dt.datetime.strptime(stamp, fmt)
        if date.strftime("%Y/%m/") != MONTH:
            raise ValueError("date/path mismatch")
        if path in candidates:
            raise ValueError("duplicate native dataset path")
        candidates[path] = {
            "url_path": path, "filename_date_or_cycle_candidate": stamp,
            "declared_catalogue_dates": [
                {"type": x.attrib.get("type"), "value": x.text}
                for x in d.findall(NS + "date")
            ],
            "provider_attested_initialization_utc": None,
        }
    return sorted(candidates.values(), key=lambda x: x["url_path"])


def probe(out):
    out.mkdir(parents=True, exist_ok=False)
    report = {"schema": "geo-obs-socib-catalogue/0.1",
              "started_at_utc": utc_now(), "month": MONTH, "streams": {},
              "data_access": "NOT_ATTEMPTED", "operational": False,
              "ledger_eligible": False, "portus_access": False,
              "licence_review": "PENDING_PRODUCT_TERMS"}
    opener = urllib.request.build_opener(NoRedirect())
    for source, (prefix, _) in SOURCES.items():
        url = ROOT + prefix + MONTH + "catalog.xml"
        row = {"url": url, "status": "UNKNOWN", "candidates": [],
               "request_started_at_utc": utc_now()}
        report["streams"][source] = row
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "MeteoPortinatx metadata research/0.1"})
            with opener.open(request, timeout=15) as response:
                row["http_status"] = response.status
                if response.geturl() != url or response.status != 200:
                    raise ValueError("unexpected response")
                raw = response.read(CAP + 1)
            if len(raw) > CAP:
                raise ValueError("metadata cap")
            name = source + ".xml"
            (out / name).write_bytes(raw)
            row.update(asset=name, bytes=len(raw), sha256=sha(raw))
            row["candidates"] = parse(raw, source)
            row["status"] = "NATIVE_CANDIDATES" if row["candidates"] else "UNKNOWN"
            if not row["candidates"]:
                row["reason"] = "NO_EXACT_MONTHLY_NATIVE_PATHS"
        except urllib.error.HTTPError as e:
            row.update(reason="HTTP_ERROR", http_status=e.code)
        except (OSError, ValueError, ET.ParseError) as e:
            row.update(reason=type(e).__name__)
        finally:
            row["request_finished_at_utc"] = utc_now()
    report["finished_at_utc"] = utc_now()
    report["gate"] = "CATALOGUE_CANDIDATES_ONLY" if all(
        r["status"] == "NATIVE_CANDIDATES" for r in report["streams"].values()) else "UNKNOWN"
    report["sha256_receipt"] = sha(canonical(report))
    (out / "receipt.json").write_bytes(canonical(report) + b"\n")
    print("SOCIB " + report["gate"] + "; no field access")
    return 0 if report["gate"] == "CATALOGUE_CANDIDATES_ONLY" else 2


def self_test():
    import unittest

    class Tests(unittest.TestCase):
        def xml(self, paths):
            return ('<catalog xmlns="http://www.unidata.ucar.edu/namespaces/thredds/InvCatalog/v1.0">'
                    + "".join('<dataset urlPath="' + p + '"><date type="modified">2026-12-20T09:00:00Z</date></dataset>'
                              for p in paths) + "</catalog>").encode()

        def test_exact_native_paths(self):
            p = "operational_models/oceanographical/hydrodynamics/model_run_aggregation/wmop_surface/files/2026/12/"
            r = parse(self.xml([p + "roms_wmop_surface_20261220.nc", p + "latest.nc",
                                p + "roms_wmop_surface_20261120.nc.bak"]), "wmop")
            self.assertEqual(len(r), 1)
            self.assertIsNone(r[0]["provider_attested_initialization_utc"])

        def test_sapo_cycle_candidate(self):
            p = "operational_models/oceanographical/wave/model_run_aggregation/sapo_pitiuses/files/2026/12/"
            r = parse(self.xml([p + "sapo_pitiuses_swan_20261220000000.nc"]), "sapo")
            self.assertEqual(r[0]["filename_date_or_cycle_candidate"], "20261220000000")
            self.assertIsNone(r[0]["provider_attested_initialization_utc"])

        def test_fail_closed(self):
            p = "operational_models/oceanographical/hydrodynamics/model_run_aggregation/wmop_surface/files/2026/12/"
            f = p + "roms_wmop_surface_20261220.nc"
            for bad in (self.xml([f, f]), self.xml([p + "roms_wmop_surface_20261120.nc"]),
                        b"<!DOCTYPE x><x/>", b"<html/>", b"x" * (CAP + 1)):
                with self.assertRaises((ValueError, ET.ParseError)):
                    parse(bad, "wmop")
            self.assertEqual(parse(self.xml([]), "wmop"), [])

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--out", type=Path)
    args = p.parse_args()
    raise SystemExit(self_test() if args.self_test else probe(args.out))
