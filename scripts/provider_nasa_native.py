"""Bounded NASA native-original pilot; transport evidence only."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, unquote, urljoin, urlsplit
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

import geo_obs_satellite_catalogue as sat
import provider_public_native as public

# Pinned from successful run 50837792676 / artifact 17453204369.
TARGETS = {
    "imerg_late": ("G3809180587-GES_DISC", "C2723754845-GES_DISC", "2025-10-12"),
    "viirs_snow": ("G3502450010-NSIDC_CPRD", "C3173441659-NSIDC_CPRD", "2025-03-01"),
    "modis_albedo": (None, "C2278860820-LPCLOUD", "2025-03-01"),
    "smap_l4": (None, "C3480440870-NSIDC_CPRD", "2025-10-12"),
}
# Exact catalogue inventory from run 50837792676; not an authorization to download all.
CANDIDATES = {
    "modis_albedo": set(("G3433331942-LPCLOUD G3433395688-LPCLOUD G3434715711-LPCLOUD "
                         "G3436154917-LPCLOUD G3440253594-LPCLOUD G3440295317-LPCLOUD "
                         "G3440869681-LPCLOUD G3442122429-LPCLOUD").split()),
    "smap_l4": set(("G4356509762-NSIDC_CPRD G4356499270-NSIDC_CPRD G4356499184-NSIDC_CPRD "
                    "G4356499338-NSIDC_CPRD G4356499392-NSIDC_CPRD G4356499316-NSIDC_CPRD "
                    "G4356499368-NSIDC_CPRD G4356499399-NSIDC_CPRD G4356498928-NSIDC_CPRD").split()),
}
HOSTS = {
    "modis_albedo": {"data.lpdaac.earthdatacloud.nasa.gov"},
    "smap_l4": {"data.nsidc.earthdatacloud.nasa.gov", "n5eil01u.ecs.nsidc.org"},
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
            or not name.lower().endswith((".hdf5", ".h5", ".nc", ".nc4", ".hdf"))):
        raise ValueError("unapproved native data URL")
    if product == "imerg_late" and not re.fullmatch(
            r"3B-HHR-L[.].*20251012-S\d{6}-E\d{6}[.].*[.]V07[A-Z]?[.]HDF5", name):
        raise ValueError("unexpected IMERG filename")
    if product == "viirs_snow" and not name.startswith("VNP10A1.A2025060."):
        raise ValueError("unexpected VIIRS date/product")
    if product == "modis_albedo" and not re.fullmatch(
            r"MCD43A3\.A2025060\.h18v04\.061\.\d+\.hdf", name):
        raise ValueError("unexpected MODIS tile/date/version")
    if product == "smap_l4" and not re.fullmatch(
            r"SMAP_L4_SM_gph_20251012T013000_Vv\d+_\d+\.h5", name):
        raise ValueError("unexpected SMAP interval/product")
    return name


def candidate_links(product, umm):
    choices = {}
    for link in umm.get("RelatedUrls", []):
        if link.get("Type") != "GET DATA" or link.get("Subtype") not in (None, "DIRECT DOWNLOAD"):
            continue
        try:
            name = approved_link(product, link["URL"])
        except ValueError:
            continue
        choices[link["URL"]] = name
    return choices


def select_extended(product, items, cid, day):
    ids = [row["meta"]["concept-id"] for row in items]
    if set(ids) != CANDIDATES[product] or len(ids) != len(set(ids)):
        raise ValueError("catalogue inventory changed; review required")
    matched = []
    for row in items:
        if row["meta"]["collection-concept-id"] != cid:
            raise ValueError("collection mismatch")
        if candidate_links(product, row["umm"]):
            matched.append(row)
    if len(matched) != 1:
        raise ValueError("native target unresolved or ambiguous")
    item = matched[0]
    tr = item["umm"]["TemporalExtent"]["RangeDateTime"]
    start = public.utc(datetime.fromisoformat(tr["BeginningDateTime"].replace("Z","+00:00")))
    end = public.utc(datetime.fromisoformat(tr["EndingDateTime"].replace("Z","+00:00")))
    target = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
    if product == "smap_l4" and (start != target or not 10799 <= (end-start).total_seconds() <= 10800):
        raise ValueError("SMAP interval support mismatch")
    if product == "modis_albedo" and not start <= target + timedelta(hours=12) <= end:
        raise ValueError("MODIS nominal day not covered")
    return item


def discover(product, fetch=sat.get):
    gid, cid, day = TARGETS[product]
    if product in CANDIDATES:
        domain = public.PRODUCTS[product][2]
        raw = fetch(public.cmr_url("granules", {"collection_concept_id": cid,
            "temporal": f"{day}T00:00:00Z,{day}T23:59:59Z",
            "bounding_box": ",".join(map(str,public.DOMAINS[domain])), "page_size": public.LIMIT}))
        hits, items = public.page(raw)
        if hits != len(items):
            raise ValueError("catalogue page incomplete")
        item = select_extended(product,items,cid,day)
        gid = item["meta"]["concept-id"]
    else:
        raw = fetch(public.cmr_url("granules", {"concept_id": gid, "page_size": 1}))
        hits, items = public.page(raw)
        if hits != 1 or len(items) != 1:
            raise ValueError("pinned granule unresolved")
        item = items[0]
    meta, umm = item["meta"], item["umm"]
    if meta["concept-id"] != gid or meta["collection-concept-id"] != cid:
        raise ValueError("pinned identity mismatch")
    tr = umm["TemporalExtent"]["RangeDateTime"]
    if product not in CANDIDATES and tr["BeginningDateTime"][:10] != day:
        raise ValueError("pinned date mismatch")
    choices = candidate_links(product, umm)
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


class TransportFailure(ValueError):
    def __init__(self, reason, status=None):
        super().__init__(reason)
        self.reason=reason
        self.status=status


def redirect_destination(product, origin, current, location, name):
    if not location or len(location)>8192:
        raise TransportFailure("REDIRECT_LOCATION_MISSING_OR_OVERSIZED")
    dest=urljoin(current,location)
    p=urlsplit(dest)
    if p.scheme!="https" or not p.hostname or p.netloc!=p.hostname or p.fragment:
        raise TransportFailure("REDIRECT_UNSAFE_DESTINATION")
    if p.hostname=="urs.earthdata.nasa.gov":
        raise TransportFailure("EARTHDATA_LOGIN_REQUIRED")
    if p.hostname==origin:
        if approved_link(product,dest)!=name:
            raise TransportFailure("REDIRECT_OBJECT_CHANGED")
        return dest
    # Signed HTTPS storage URLs are bearer-free; no arbitrary destination and
    # no forwarding Earthdata Authorization, cookies or referrers.
    aws=re.fullmatch(r"(?:(?:[a-z0-9-]+\.)?s3(?:[.-][a-z0-9-]+){0,3}\.amazonaws\.com|[a-z0-9-]+\.cloudfront\.net)",p.hostname)
    keys={k.lower() for k,v in parse_qs(p.query,keep_blank_values=False).items() if v}
    signed=({"x-amz-signature","x-amz-credential","x-amz-expires","x-amz-date"}<=keys
            or {"signature","key-pair-id"}<=keys and bool({"policy","expires"}&keys))
    if not aws or not signed:
        raise TransportFailure("REDIRECT_STORAGE_NOT_APPROVED_OR_UNSIGNED")
    return dest


def download(product, url, token, target, opener=None):
    name=approved_link(product,url)
    origin=urlsplit(url).hostname
    if not token or any(x.isspace() for x in token):
        raise TransportFailure("EARTHDATA_TOKEN_MISSING_OR_INVALID")
    opener=opener or build_opener(NoRedirect())
    current=url
    # Once redirected away from the trusted origin, never attach the bearer again.
    forwarded=False
    for hop in range(4):
        headers={"Accept-Encoding":"identity","User-Agent":"MeteoPortinatx/0.8"}
        if not forwarded and urlsplit(current).hostname==origin:
            headers["Authorization"]="Bearer "+token
        req=Request(current,headers=headers)
        try:
            res=opener.open(req,timeout=60)
        except HTTPError as exc:
            with exc:
                if exc.code not in (301,302,303,307,308):
                    raise TransportFailure("HTTP_DOWNLOAD_REJECTED",exc.code) from None
                if hop==3:
                    raise TransportFailure("REDIRECT_LIMIT",exc.code) from None
                current=redirect_destination(product,origin,current,exc.headers.get("Location"),name)
                forwarded=forwarded or urlsplit(current).hostname!=origin
                continue
        with res,target.open("xb") as out:
            if res.status!=200 or res.headers.get("Content-Encoding","identity")!="identity":
                raise TransportFailure("UNEXPECTED_HTTP_RESPONSE",res.status)
            length=res.headers.get("Content-Length")
            if length is not None and not 0<int(length)<=MAX_BYTES:
                raise TransportFailure("TRANSFER_CAP_EXCEEDED")
            size=0
            while block:=res.read(1024**2):
                size+=len(block)
                if size>MAX_BYTES:
                    raise TransportFailure("TRANSFER_CAP_EXCEEDED")
                out.write(block)
            if length is not None and size!=int(length):
                raise TransportFailure("TRUNCATED_HTTP_RESPONSE")
        return
    raise TransportFailure("REDIRECT_LIMIT")


def verify(raw, item):
    hdf4 = item["name"].lower().endswith(".hdf")
    signature = b"\x0e\x03\x13\x01" if hdf4 else b"\x89HDF\r\n\x1a\n"
    if not 8 <= len(raw) <= MAX_BYTES or not raw.startswith(signature):
        raise ValueError("native signature/size failed")
    for alg, value in item["provider_checksums"]:
        if hashlib.new(alg, raw).hexdigest() != value:
            raise ValueError("provider checksum mismatch")
    return {"bytes": len(raw), "sha256": public.sha(raw),
            "provider_checksum_verified": bool(item["provider_checksums"]),
            "format": "HDF4_SIGNATURE_ONLY" if hdf4 else "HDF5_SIGNATURE_ONLY", "semantic_qc": "PENDING"}


def readback(store, path, raw):
    meta = store.stat(path)
    if meta is None or int(meta["size"]) != len(raw) or meta["sha256"] != public.sha(raw):
        raise ValueError("archive metadata mismatch")
    if store.get(path) != raw:
        raise ValueError("archive bytes mismatch")


def acquire(product, store, token, fetch=sat.get, transfer=download, progress=None):
    from archive_store import check_quota
    progress=progress if progress is not None else {}
    progress['stage']='CATALOGUE'
    metadata, item, url = discover(product, fetch)
    prefix = "providers/nasa/native/v1/" + item["granule_id"] + "/" + public.sha(metadata)
    original, catalogue, receipt = [prefix + "/" + x for x in
                                   (item["name"], "catalogue.json", "receipt.json")]
    progress['stage']='ARCHIVE_LOOKUP'
    existing = [store.stat(path) for path in (original, catalogue, receipt)]
    if all(x is not None for x in existing):
        progress['stage']='ARCHIVE_RESTORE'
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
    progress['stage']='ARCHIVE_QUOTA'
    if check_quota(store.quota(), MAX_BYTES + len(metadata) + RESERVE) is not True:
        raise ValueError("quota unavailable or insufficient")
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / item["name"]
        progress['stage']='NATIVE_TRANSFER'
        transfer(product, url, token, path)
        if not 8 <= path.stat().st_size <= MAX_BYTES:
            raise ValueError("invalid size")
        raw = path.read_bytes()
    progress['stage']='NATIVE_SIGNATURE_CHECKSUM'
    checked = verify(raw, item)
    report = {"schema": "nasa-native-pilot/1", "product": product, "identity": item,
              "native": checked, "catalogue_sha256": public.sha(metadata),
              "operational": False, "ledger_eligible": False}
    progress['stage']='ARCHIVE_WRITE_READBACK'
    for path, data in ((original, raw), (catalogue, metadata), (receipt, public.encode(report))):
        store.put(path, data)
        readback(store, path, data)
    return {"state": "NATIVE_BYTES_READBACK_VERIFIED", "receipt": report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--product", choices=TARGETS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.execute and args.preflight:
        parser.error("choose one mode")
    if args.preflight:
        try:
            _, item, _ = discover(args.product)
            report = {"state":"CATALOGUE_NATIVE_LINK_VERIFIED", "product":args.product,
                      "identity":item, "native_download":False,"operational":False}
        except Exception as exc:
            report = {"state":"UNKNOWN","product":args.product,"error_type":type(exc).__name__}
    elif not args.execute:
        # Public plan prints identity only, never provider download URLs.
        report = {"state": "PLAN_ONLY", "target": TARGETS[args.product]}
    else:
        progress={"stage":"AUTHORIZED_CONTEXT_CHECK"}
        try:
            if (os.getenv("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
                    or os.getenv("GITHUB_REF") != "refs/heads/release/0.8.0-dev"
                    or os.getenv("GITHUB_EVENT_NAME") not in ("push","workflow_dispatch")
                    or os.getenv("GDRIVE_FOLDER_ID") != ROOT):
                raise PermissionError("authorized release and archive required")
            progress["stage"]="TOKEN_PRESENCE"
            token=os.environ.get("EARTHDATA_TOKEN","").strip()
            if not token:
                raise TransportFailure("EARTHDATA_TOKEN_MISSING_OR_INVALID")
            progress["stage"]="ARCHIVE_INIT"
            from archive_store import GDriveStore
            with tempfile.TemporaryDirectory() as state:
                report=acquire(args.product,GDriveStore(state_dir=state),token,progress=progress)
        except Exception as exc:
            if isinstance(exc,TransportFailure):
                progress["reason"]=exc.reason
                if exc.status is not None:
                    progress["http_status"]=exc.status
            elif isinstance(exc,HTTPError):
                progress["http_status"]=exc.code
            report={"state":"UNKNOWN","product":args.product,"error_type":type(exc).__name__,
                    "diagnostic":progress,"operational":False}
    args.out.write_bytes(public.encode(report))
    return int(report["state"] == "UNKNOWN")


if __name__ == "__main__":
    raise SystemExit(main())
