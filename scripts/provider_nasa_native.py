"""Bounded NASA native-original pilot; transport evidence only."""
import argparse
import hashlib
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import geo_obs_satellite_catalogue as sat
import provider_public_native as public

# Pinned from successful run 50837792676 / artifact 17453204369.
TARGETS = {
    "imerg_late": ("G3809180587-GES_DISC", "C2723754845-GES_DISC", "2025-10-12"),
    "viirs_snow": ("G3502450010-NSIDC_CPRD", "C3173441659-NSIDC_CPRD", "2025-03-01"),
}
HOSTS = {
    "imerg_late": {"gpm1.gesdisc.eosdis.nasa.gov", "gpm2.gesdisc.eosdis.nasa.gov",
                   "data.gesdisc.earthdata.nasa.gov"},
    "viirs_snow": {"data.nsidc.earthdatacloud.nasa.gov", "n5eil01u.ecs.nsidc.org"},
}
MAX_BYTES = 128 * 1024**2
RESERVE = 1024**3
ROOT = "1D7toYWSe_ta-45Y8OCv1SN2RvDLopO1w"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def approved_link(product, url):
    p = urlsplit(url)
    name = unquote(p.path.rsplit("/", 1)[-1])
    if (p.scheme != "https" or p.netloc not in HOSTS[product] or p.query or p.fragment
            or not re.fullmatch(r"[A-Za-z0-9._-]{1,240}", name)
            or not name.lower().endswith((".hdf5", ".h5", ".nc", ".nc4"))):
        raise ValueError("unapproved native data URL")
    if product == "imerg_late" and not re.fullmatch(
            r"3B-HHR-L[.].*20251012-S\d{6}-E\d{6}[.].*[.]V07[A-Z]?[.]HDF5", name):
        raise ValueError("unexpected IMERG filename")
    if product == "viirs_snow" and not name.startswith("VNP10A1.A2025060."):
        raise ValueError("unexpected VIIRS date/product")
    return name


def discover(product, fetch=sat.get):
    gid, cid, day = TARGETS[product]
    raw = fetch(public.cmr_url("granules", {"concept_id": gid, "page_size": 1}))
    hits, items = public.page(raw)
    if hits != 1 or len(items) != 1:
        raise ValueError("pinned granule unresolved")
    item = items[0]
    meta, umm = item["meta"], item["umm"]
    if meta["concept-id"] != gid or meta["collection-concept-id"] != cid:
        raise ValueError("pinned identity mismatch")
    tr = umm["TemporalExtent"]["RangeDateTime"]
    if tr["BeginningDateTime"][:10] != day:
        raise ValueError("pinned date mismatch")
    choices = {}
    for link in umm.get("RelatedUrls", []):
        if link.get("Type") != "GET DATA" or link.get("Subtype") not in (None, "DIRECT DOWNLOAD"):
            continue
        try:
            name = approved_link(product, link["URL"])
        except ValueError:
            continue
        choices[link["URL"]] = name
    # Do not silently choose between different native objects.
    if len(choices) != 1:
        raise ValueError("native link missing or ambiguous")
    url, name = next(iter(choices.items()))
    advertised = []
    for entry in umm.get("DataGranule", {}).get("ArchiveAndDistributionInformation", []):
        if entry.get("Name") == name and entry.get("Checksum"):
            checksum = entry["Checksum"]
            algorithm = str(checksum.get("Algorithm", "")).lower().replace("-", "")
            value = str(checksum.get("Value", "")).lower()
            if algorithm in ("sha256", "md5"):
                if not re.fullmatch("[0-9a-f]{%d}" % (64 if algorithm == "sha256" else 32), value):
                    raise ValueError("invalid provider checksum")
                advertised.append((algorithm, value))
    return raw, {"granule_id": gid, "collection": cid, "day": day, "name": name,
                 "revision": meta.get("revision-id"), "temporal_extent": tr,
                 "provider_checksums": [list(x) for x in sorted(set(advertised))]}, url


def download(product, url, token, target):
    approved_link(product, url)
    if not token or any(x.isspace() for x in token):
        raise ValueError("Earthdata token not configured")
    req = Request(url, headers={"Authorization": "Bearer " + token,
                               "Accept-Encoding": "identity", "User-Agent": "MeteoPortinatx/0.8"})
    with build_opener(NoRedirect()).open(req, timeout=60) as res, target.open("xb") as out:
        if res.status != 200 or res.headers.get("Content-Encoding", "identity") != "identity":
            raise ValueError("unexpected HTTP response")
        length = res.headers.get("Content-Length")
        if length is not None and not 0 < int(length) <= MAX_BYTES:
            raise ValueError("original exceeds transfer cap")
        size = 0
        while block := res.read(1024**2):
            size += len(block)
            if size > MAX_BYTES:
                raise ValueError("transfer cap exceeded")
            out.write(block)
        if length is not None and size != int(length):
            raise ValueError("truncated HTTP response")


def verify(raw, item):
    if not 8 <= len(raw) <= MAX_BYTES or raw[:8] != b"\x89HDF\r\n\x1a\n":
        raise ValueError("native HDF5 signature/size failed")
    for alg, value in item["provider_checksums"]:
        if hashlib.new(alg, raw).hexdigest() != value:
            raise ValueError("provider checksum mismatch")
    return {"bytes": len(raw), "sha256": public.sha(raw),
            "provider_checksum_verified": bool(item["provider_checksums"]),
            "format": "HDF5_SIGNATURE_ONLY", "semantic_qc": "PENDING"}


def readback(store, path, raw):
    meta = store.stat(path)
    if meta is None or int(meta["size"]) != len(raw) or meta["sha256"] != public.sha(raw):
        raise ValueError("archive metadata mismatch")
    if store.get(path) != raw:
        raise ValueError("archive bytes mismatch")


def acquire(product, store, token, fetch=sat.get, transfer=download):
    from archive_store import check_quota
    metadata, item, url = discover(product, fetch)
    prefix = "providers/nasa/native/v1/" + item["granule_id"] + "/" + public.sha(metadata)
    original, catalogue, receipt = [prefix + "/" + x for x in
                                   (item["name"], "catalogue.json", "receipt.json")]
    existing = [store.stat(path) for path in (original, catalogue, receipt)]
    if all(x is not None for x in existing):
        raw = store.get(original)
        checked = verify(raw, item)
        readback(store, original, raw)
        readback(store, catalogue, metadata)
        report = {"schema": "nasa-native-pilot/1", "product": product, "identity": item,
                  "native": checked, "catalogue_sha256": public.sha(metadata),
                  "operational": False, "ledger_eligible": False}
        readback(store, receipt, public.encode(report))
        return {"state": "EXISTING_VERIFIED", "receipt": report}
    if any(x is not None for x in existing):
        raise ValueError("partial archive; preserve for reconciliation")
    if check_quota(store.quota(), MAX_BYTES + len(metadata) + RESERVE) is not True:
        raise ValueError("quota unavailable or insufficient")
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / item["name"]
        transfer(product, url, token, path)
        if not 8 <= path.stat().st_size <= MAX_BYTES:
            raise ValueError("invalid size")
        raw = path.read_bytes()
    checked = verify(raw, item)
    report = {"schema": "nasa-native-pilot/1", "product": product, "identity": item,
              "native": checked, "catalogue_sha256": public.sha(metadata),
              "operational": False, "ledger_eligible": False}
    for path, data in ((original, raw), (catalogue, metadata), (receipt, public.encode(report))):
        store.put(path, data)
        readback(store, path, data)
    return {"state": "NATIVE_BYTES_READBACK_VERIFIED", "receipt": report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--product", choices=TARGETS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if not args.execute:
        # Public plan prints identity only, never provider download URLs.
        report = {"state": "PLAN_ONLY", "target": TARGETS[args.product]}
    else:
        if (os.getenv("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
                or os.getenv("GITHUB_REF") != "refs/heads/release/0.8.0-dev"
                or os.getenv("GITHUB_EVENT_NAME") not in ("push", "workflow_dispatch")
                or os.getenv("GDRIVE_FOLDER_ID") != ROOT):
            raise SystemExit("authorized release and archive required")
        try:
            from archive_store import GDriveStore
            with tempfile.TemporaryDirectory() as state:
                report = acquire(args.product, GDriveStore(state_dir=state),
                                 os.environ["EARTHDATA_TOKEN"])
        except Exception as exc:
            report = {"state": "UNKNOWN", "error_type": type(exc).__name__}
    args.out.write_bytes(public.encode(report))
    return int(report["state"] == "UNKNOWN")


if __name__ == "__main__":
    raise SystemExit(main())
