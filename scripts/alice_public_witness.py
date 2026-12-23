"""One-shot public ALICE source witness; no secrets or operational admission."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlencode, unquote, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import HTTPError
import xml.etree.ElementTree as ET

MIB = 1024**2
SOCIB = "https://thredds.socib.es/thredds/"
SAPO = "operational_models/oceanographical/wave/model_run_aggregation/sapo_pitiuses/files/2025/10/"
WMOP = "operational_models/oceanographical/hydrodynamics/model_run_aggregation/wmop_surface/files/2025/10/"
SAPO_FILE = SAPO + "sapo_pitiuses_swan_20251010000000.nc"
WMOP_FILE = WMOP + "roms_wmop_surface_20251012.nc"
RADAR = "https://api.meteogate.eu/eu-eumetnet-weather-radar/collections/observations/locations/0-20010-0-OPERA"
CNIG = "https://centrodedescargas.cnig.es/CentroDescargas/"
RADAR_HOSTS = {
    "s3.r1.cloud.eumetsat.int", "s3.waw3-1.cloudferro.com",
    "object-store.os-api.cci1.ecmwf.int",
}
TARGETS = ("sapo", "wmop", "acrr", "dbzh", "cnig")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def radar_url(target):
    if target not in ("acrr", "dbzh"):
        raise ValueError("radar target")
    return RADAR + "?" + urlencode({
        "datetime": "2025-10-12T06:00Z/2025-10-12T06:30Z",
        "f": "CoverageJSON", "standard_name": target.upper(), "format": "ODIM",
    })


def approved(url, target):
    p = urlsplit(url)
    if p.scheme != "https" or p.username or p.password or p.port or p.fragment:
        raise ValueError("unsafe URL")
    if target == "sapo":
        return url == SOCIB + "fileServer/" + SAPO_FILE
    if target == "wmop":
        return url in (SOCIB + "catalog/" + WMOP + "catalog.xml",
                       SOCIB + "fileServer/" + WMOP_FILE)
    if target == "cnig":
        return url in (CNIG + "modelo-digital-terreno-mdt50cm",
                       CNIG + "lidar-tercera-cobertura")
    if target in ("acrr", "dbzh"):
        if url == radar_url(target):
            return True
        if p.netloc not in RADAR_HOSTS or p.query:
            return False
        path = unquote(p.path)
        if ".." in path or not re.search(r"/2025/10/12/OPERA/COMP/", path):
            return False
        pattern = (r"OPERA@20251012T0700@0@ACRR\.h5" if target == "acrr" else
                   r"OPERA@20251012T06(?:00|10|20|30)@0@DBZH\.h5")
        return re.fullmatch(pattern, path.rsplit("/", 1)[-1]) is not None
    return False


def fetch(url, target, out, cap):
    if not approved(url, target):
        raise ValueError("endpoint outside fixed contract")
    req = Request(url, headers={"User-Agent": "MeteoPortinatx-ALICE15/0.8",
                                "Accept-Encoding": "identity"})
    digest = hashlib.sha256()
    size = 0
    partial = out.with_suffix(out.suffix + ".part")
    try:
        with build_opener(NoRedirect()).open(req, timeout=60) as res:
            if res.status != 200 or res.headers.get("Content-Encoding", "identity") != "identity":
                raise ValueError("unexpected response")
            declared = res.headers.get("Content-Length")
            if declared is not None and not 0 < int(declared) <= cap:
                raise ValueError("declared size cap")
            with partial.open("xb") as f:
                while True:
                    data = res.read(min(MIB, cap-size+1))
                    if not data:
                        break
                    size += len(data)
                    if size > cap:
                        raise ValueError("stream size cap")
                    digest.update(data)
                    f.write(data)
            if not size or (declared is not None and size != int(declared)):
                raise ValueError("empty or incomplete body")
        partial.rename(out)
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    return {"name": out.name, "bytes": size, "sha256": digest.hexdigest()}


def strings(obj):
    if isinstance(obj, dict):
        for value in obj.values():
            yield from strings(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from strings(value)
    elif isinstance(obj, str):
        yield obj


def radar_links(raw, target):
    parsed = json.loads(raw)
    links = set()
    for url in strings(parsed):
        if not url.startswith("https://"):
            continue
        try:
            if approved(url, target) and url != radar_url(target):
                links.add(url)
        except ValueError:
            continue
    return sorted(links, key=lambda x: (unquote(urlsplit(x).path).rsplit("/",1)[-1], x))


def nc_signature(path):
    with path.open("rb") as f:
        head = f.read(8)
    return head.startswith((b"CDF\x01", b"CDF\x02", b"CDF\x05", b"\x89HDF\r\n\x1a\n"))


def capture(target, out, report, get=fetch):
    def record(url, name, cap):
        report["attempts"] += 1
        path = out / name
        info = get(url, target, path, cap)
        report["files"].append(info)
        return path

    if target == "cnig":
        for name in ("modelo-digital-terreno-mdt50cm", "lidar-tercera-cobertura"):
            record(CNIG + name, name + ".html", 4*MIB)
        report["state"] = "CATALOGUES_RECEIVED_LOCAL_TILE_ID_PENDING"
        return
    if target == "sapo":
        p = record(SOCIB + "fileServer/" + SAPO_FILE, SAPO_FILE.rsplit("/",1)[-1], 64*MIB)
        if not nc_signature(p):
            raise ValueError("NetCDF signature mismatch")
        report["state"] = "SOURCE_CONTAINER_RECEIVED_SEMANTIC_QC_PENDING"
        return
    if target == "wmop":
        c = record(SOCIB + "catalog/" + WMOP + "catalog.xml", "wmop-catalog.xml", 4*MIB)
        root = ET.fromstring(c.read_bytes())
        entries = [e.get("urlPath") for e in root.iter() if e.get("urlPath") == WMOP_FILE]
        if len(entries) != 1:
            report["state"] = "EXACT_WMOP_DATASET_NOT_CONFIRMED"
            return
        p = record(SOCIB + "fileServer/" + WMOP_FILE, WMOP_FILE.rsplit("/",1)[-1], 256*MIB)
        if not nc_signature(p):
            raise ValueError("NetCDF signature mismatch")
        report["state"] = "SOURCE_CONTAINER_RECEIVED_SEMANTIC_QC_PENDING"
        return
    c = record(radar_url(target), target + "-metadata.json", 4*MIB)
    raw = c.read_bytes()
    # Anonymous catalogues may nevertheless return temporary signed URLs. Do not publish them.
    if re.search(rb"(?i)x-amz-signature|x-amz-credential|access_token|signature=", raw):
        c.unlink()
        report["files"][-1]["withheld"] = True
        report["state"] = "SIGNED_LINKS_WITHHELD"
        return
    links = radar_links(raw, target)
    if not links:
        report["state"] = "CATALOGUE_RECEIVED_NO_APPROVED_EXACT_OBJECT"
        return
    # At most one exact composite in each quantity. Prefer earliest named candidate.
    url = links[0]
    name = unquote(urlsplit(url).path).rsplit("/",1)[-1]
    p = record(url, name, 64*MIB)
    with p.open("rb") as f:
        if f.read(8) != b"\x89HDF\r\n\x1a\n":
            raise ValueError("ODIM container signature")
    report["state"] = "SOURCE_CONTAINER_RECEIVED_SEMANTIC_QC_PENDING"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=TARGETS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        print("PLAN_ONLY")
        return 0
    args.out.mkdir(parents=True, exist_ok=False)
    report = {"schema": "alice-public-witness/1", "target": args.target,
              "state": "UNKNOWN", "attempts": 0, "files": [],
              "operational": False, "ledger_eligible": False, "physical_validation": False}
    try:
        capture(args.target, args.out, report)
    except HTTPError as exc:
        report.update(error_type="HTTPError", http_status=exc.code)
    except Exception as exc:
        report["error_type"] = type(exc).__name__
    (args.out/"receipt.json").write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    print(report["state"], report["attempts"])
    return int(report["state"] != "SOURCE_CONTAINER_RECEIVED_SEMANTIC_QC_PENDING")


if __name__ == "__main__":
    raise SystemExit(main())
