#!/usr/bin/env python3
"""SOCIB public catalogue-only probe; no NetCDF or OPeNDAP field requests."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import time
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
MAX_CAP = 4 * CAP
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


def parse(raw, source, cap=CAP):
    if cap not in (CAP, MAX_CAP) or len(raw) > cap or re.search(br"<!\s*(DOCTYPE|ENTITY)", raw, re.I):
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


def probe(out, timeout=15, cap=CAP):
    if cap not in (CAP, MAX_CAP):
        raise ValueError('unsupported metadata cap')
    if timeout not in (15, 40):
        raise ValueError('unsupported socket timeout')
    out.mkdir(parents=True, exist_ok=False)
    report = {"schema": "geo-obs-socib-catalogue/0.1",
              "started_at_utc": utc_now(), "month": MONTH, "streams": {},
              "socket_timeout_seconds": timeout, "metadata_cap_bytes": cap,
              "data_access": "NOT_ATTEMPTED", "operational": False,
              "ledger_eligible": False, "portus_access": False,
              "licence_review": "PENDING_PRODUCT_TERMS"}
    opener = urllib.request.build_opener(NoRedirect())
    for source, (prefix, _) in SOURCES.items():
        url = ROOT + prefix + MONTH + "catalog.xml"
        row = {"url": url, "status": "UNKNOWN", "candidates": [],
               "request_started_at_utc": utc_now()}
        report["streams"][source] = row
        started = time.monotonic()
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "MeteoPortinatx metadata research/0.1"})
            with opener.open(request, timeout=timeout) as response:
                row["http_status"] = response.status
                row["response_url_exact"] = response.geturl() == url
                row["content_type"] = response.headers.get_content_type()
                if not row["response_url_exact"] or response.status != 200:
                    row["reason"] = "RESPONSE_IDENTITY_MISMATCH"
                    continue
                raw = response.read(cap + 1)
            row["bounded_bytes_read"] = len(raw)
            if len(raw) > cap:
                row["reason"] = "METADATA_CAP_EXCEEDED"
                continue
            name = source + ".xml"
            (out / name).write_bytes(raw)
            row.update(asset=name, bytes=len(raw), sha256=sha(raw))
            row["validation_stage"] = "XML_PARSE"
            row["candidates"] = parse(raw, source, cap)
            row["validation_stage"] = "NATIVE_PATH_CHECK"
            row["status"] = "NATIVE_CANDIDATES" if row["candidates"] else "UNKNOWN"
            if not row["candidates"]:
                row["reason"] = "NO_EXACT_MONTHLY_NATIVE_PATHS"
        except urllib.error.HTTPError as e:
            row.update(reason="HTTP_ERROR", http_status=e.code)
        except urllib.error.URLError as e:
            row.update(reason="TIMEOUT" if isinstance(e.reason, TimeoutError) else "URL_ERROR",
                       transport_error_type=type(e.reason).__name__)
        except TimeoutError:
            row.update(reason="TIMEOUT", transport_error_type="TimeoutError")
        except ET.ParseError:
            row.update(reason="XML_PARSE_ERROR")
        except ValueError:
            row.update(reason="CATALOGUE_VALIDATION_REJECTED" if row.get("validation_stage") == "XML_PARSE" else "TRANSPORT_VALIDATION_REJECTED")
        except OSError as e:
            row.update(reason=type(e).__name__)
        finally:
            row["request_finished_at_utc"] = utc_now()
            row["elapsed_monotonic_seconds"] = round(time.monotonic()-started, 6)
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

        def test_timeouts_are_unknown_and_bounded(self):
            import tempfile
            from unittest.mock import patch
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)/"trial"
                with patch("urllib.request.build_opener") as factory:
                    opener = factory.return_value
                    opener.open.side_effect = [TimeoutError(), urllib.error.URLError(TimeoutError())]
                    self.assertEqual(probe(out, 40), 2)
                    self.assertEqual(opener.open.call_count, 2)
                    self.assertTrue(all(c.kwargs["timeout"] == 40 for c in opener.open.call_args_list))
                r = json.loads((out/"receipt.json").read_bytes())
                digest = r.pop("sha256_receipt")
                self.assertEqual(digest, sha(canonical(r)))
                self.assertEqual(r["gate"], "UNKNOWN")
                self.assertEqual(r["data_access"], "NOT_ATTEMPTED")
                self.assertTrue(all(x["reason"] == "TIMEOUT" and not x["candidates"]
                                    for x in r["streams"].values()))
                self.assertFalse(r["operational"])

        def test_response_identity_and_cap_diagnostics(self):
            import tempfile
            from unittest.mock import patch, MagicMock
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)/"trial"
                responses = []
                for source in SOURCES:
                    response = MagicMock()
                    response.__enter__.return_value = response
                    response.status = 200
                    response.headers.get_content_type.return_value = "application/xml"
                    url = ROOT + SOURCES[source][0] + MONTH + "catalog.xml"
                    response.geturl.return_value = url if source == "wmop" else url + "?changed"
                    response.read.return_value = b"x" * (CAP+1)
                    responses.append(response)
                with patch("urllib.request.build_opener") as factory:
                    factory.return_value.open.side_effect = responses
                    self.assertEqual(probe(out, 40), 2)
                r = json.loads((out/"receipt.json").read_bytes())
                self.assertEqual(r["streams"]["wmop"]["reason"], "METADATA_CAP_EXCEEDED")
                self.assertEqual(r["streams"]["wmop"]["bounded_bytes_read"], CAP+1)
                self.assertEqual(r["streams"]["sapo"]["reason"], "RESPONSE_IDENTITY_MISMATCH")
                responses[1].read.assert_not_called()
                self.assertEqual(sorted(x.name for x in out.iterdir()), ["receipt.json"])
                self.assertEqual(r["gate"], "UNKNOWN")

        def test_explicit_four_mib_catalogue_only(self):
            import tempfile
            from unittest.mock import patch, MagicMock
            raw = b"<catalog xmlns='http://www.unidata.ucar.edu/namespaces/thredds/InvCatalog/v1.0'>" + b" "*(CAP+1) + b"</catalog>"
            self.assertRaises(ValueError, parse, raw, "wmop")
            self.assertEqual(parse(raw, "wmop", MAX_CAP), [])
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)/"trial"
                responses = []
                for source in SOURCES:
                    response = MagicMock()
                    response.__enter__.return_value = response
                    response.status = 200
                    response.headers.get_content_type.return_value = "application/xml"
                    response.geturl.return_value = ROOT + SOURCES[source][0] + MONTH + "catalog.xml"
                    response.read.return_value = raw
                    responses.append(response)
                with patch("urllib.request.build_opener") as factory:
                    factory.return_value.open.side_effect = responses
                    self.assertEqual(probe(out, 40, MAX_CAP), 2)
                for response in responses:
                    response.read.assert_called_once_with(MAX_CAP+1)
                r = json.loads((out/"receipt.json").read_bytes())
                self.assertEqual(r["metadata_cap_bytes"], MAX_CAP)
                self.assertEqual(r["data_access"], "NOT_ATTEMPTED")
                self.assertTrue(all(x["reason"] == "NO_EXACT_MONTHLY_NATIVE_PATHS"
                                    for x in r["streams"].values()))
                self.assertTrue(all((out/(source+".xml")).read_bytes()==raw for source in SOURCES))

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
    p.add_argument("--timeout", type=int, choices=(15, 40), default=15)
    p.add_argument("--metadata-mib", type=int, choices=(1, 4), default=1)
    args = p.parse_args()
    raise SystemExit(self_test() if args.self_test else probe(args.out, args.timeout, args.metadata_mib*CAP))
