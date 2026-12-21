"""Bounded public catalogue metadata only; no native download or operational use."""
import argparse
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

BOX = (1.42, 39.06, 1.64, 39.22)
ATL24_COLLECTION = "C4312123631-NSIDC_CPRD"
ATL24_TITLE = "ATLAS/ICESat-2 L3A Along Track Coastal and Nearshore Bathymetry V003"
ATL24_NAME = re.compile(r"ATL24_\d{14}_\d{8}_\d{3}_\d{2}_003_\d{2}\.h5")
CMR = "https://cmr.earthdata.nasa.gov/search/granules.umm_json"
EUM = "https://api.eumetsat.int/data/search-products/2.0.0/os"
COLLECTIONS = {
    "0662": "FCI L1c normal",
    "0665": "FCI L1c high resolution",
    "0691": "LI Lightning Flashes",
    "0687": "LI Accumulated Flash Area",
    "0686": "LI Accumulated Flashes (detection proxy)",
    "0681": "Cloud Top Temperature and Height",
    "0412": "SLSTR L2 SST",
    "0694": "FCI hourly L3 SST",
}
MAX_BYTES = 8 * 1024 * 1024
LIMIT = 100


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def utc(s):
    if not isinstance(s, str) or not s.endswith("Z"):
        raise ValueError("UTC Z required")
    return datetime.fromisoformat(s[:-1] + "+00:00")


def plan(provider, collection=None, start=None, end=None):
    if provider == "nasa":
        if any(x is not None for x in (collection, start, end)):
            raise ValueError("NASA fixed ATL24 003 all-time inventory")
        return CMR + "?" + urlencode({
            "short_name": "ATL24", "version": "003",
            "bounding_box": ",".join(map(str, BOX)), "page_size": LIMIT,
        })
    if provider != "eumetsat" or collection not in COLLECTIONS:
        raise ValueError("unapproved catalogue")
    a, b = utc(start), utc(end)
    if not timedelta(0) < b-a <= timedelta(hours=6):
        raise ValueError("explicit window <=6 h required")
    return EUM + "?" + urlencode({
        "pi": "EO:EUM:DAT:" + collection, "format": "json",
        "dtstart": start, "dtend": end, "c": LIMIT,
    })


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get(url):
    # Fixed allowlisted endpoints from plan; no credentials, redirects or retries.
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "MeteoPortinatx-research/0.8"})
    with build_opener(NoRedirect()).open(req, timeout=20) as res:
        if res.status != 200:
            raise ValueError("HTTP response not successful")
        raw = res.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("metadata response exceeds cap")
    return raw


def unique_object(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("duplicate JSON field")
        out[k] = v
    return out


def inspect(raw, provider, collection=None, start=None, end=None):
    def invalid_constant(_):
        raise ValueError("nonfinite JSON")
    data = json.loads(raw, object_pairs_hook=unique_object, parse_constant=invalid_constant)
    if provider == "nasa":
        hits, rows = data["hits"], data["items"]
        candidates = []
        for row in rows:
            u, m = row["umm"], row["meta"]
            c = u["CollectionReference"]
            if m["collection-concept-id"] != ATL24_COLLECTION or c["EntryTitle"] != ATL24_TITLE:
                raise ValueError("wrong collection/version")
            names = [x["Identifier"] for x in u["DataGranule"]["Identifiers"]
                     if x["IdentifierType"] == "ProducerGranuleId"]
            if len(names) != 1 or not ATL24_NAME.fullmatch(names[0]):
                raise ValueError("wrong native product name")
            if not u["GranuleUR"].startswith(names[0]):
                raise ValueError("granule identity mismatch")
            ident = m["concept-id"]
            if not isinstance(ident, str) or not ident.startswith("G") or not u["GranuleUR"]:
                raise ValueError("missing granule identity")
            candidates.append({"id": ident, "granule_ur": u["GranuleUR"],
                               "producer_id": names[0],
                               "revision_id": m.get("revision-id"),
                               "temporal_extent": u.get("TemporalExtent")})
    elif provider == "eumetsat":
        if data.get("type") != "FeatureCollection":
            raise ValueError("unexpected search response")
        if collection not in COLLECTIONS:
            raise ValueError("expected collection required")
        expected = "EO:EUM:DAT:" + collection
        q = data["queries"]["request"]
        if (len(q) != 1 or q[0]["eo:parentIdentifier"] != expected
                or q[0]["time:start"] != start or q[0]["time:end"] != end
                or data["startIndex"] != 0):
            raise ValueError("unexpected query identity")
        hits, rows = data["totalResults"], data["features"]
        candidates = []
        for row in rows:
            if row.get("type") != "Feature":
                raise ValueError("invalid feature")
            ident = row["id"]
            props = row["properties"]
            if props["parentIdentifier"] != expected or props["identifier"] != ident:
                raise ValueError("wrong product identity")
            a, b = map(utc, props["date"].split("/"))
            published = utc(props["updated"])
            if not a < b or not (a < utc(end) and b > utc(start)) or published < b:
                raise ValueError("unexpected temporal support")
            candidates.append({"id": ident, "sensing_date": props["date"],
                               "updated": props["updated"],
                               "publication_lag_seconds": (published-b).total_seconds()})
    else:
        raise ValueError("unknown provider")
    if type(hits) is not int or hits < 0 or not isinstance(rows, list) or len(rows) > LIMIT:
        raise ValueError("invalid result count")
    ids = [row["id"] for row in candidates]
    if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("invalid or duplicate candidate identity")
    if hits < len(rows) or (hits > 0 and not rows):
        raise ValueError("inconsistent result count")
    return {"reported_hits": hits, "returned": len(rows),
            "complete_reported_page": hits == len(rows),
            "candidates": candidates, "native_coverage_verified": False,
            "state": "NO_CATALOGUE_MATCHES" if hits == 0 else (
                "CATALOGUE_CANDIDATES_ONLY" if hits == len(rows) else "PARTIAL_CATALOGUE_CANDIDATES")}


def run(out, provider, collection=None, start=None, end=None, fetch=get):
    url = plan(provider, collection, start, end)
    out = Path(out).resolve()
    root = Path(__file__).resolve().parents[1]
    if out == root or root in out.parents:
        raise ValueError("output must be outside repository")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {"provider": provider, "collection": collection or "ATL24.003",
              "query": url, "started_utc": now(), "state": "UNKNOWN",
              "native_coverage_verified": False, "native_download": False,
              "permission_verified": False, "ledger_eligible": False, "operational": False}
    try:
        raw = fetch(url)
        if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
            raise ValueError("invalid metadata bytes")
        (out / "catalogue-original.json").write_bytes(raw)
        report.update(raw_sha256=sha(raw), raw_bytes=len(raw))
        report.update(inspect(raw, provider, collection, start, end))
    except Exception as exc:
        # No raw errors, URLs with tokens, or credential material in logs.
        report["error_type"] = type(exc).__name__
    report["finished_utc"] = now()
    report["receipt_sha256"] = sha(json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())
    (out / "receipt.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("provider", choices=("nasa", "eumetsat"))
    p.add_argument("--collection", choices=COLLECTIONS)
    p.add_argument("--start")
    p.add_argument("--end")
    p.add_argument("--out", type=Path)
    p.add_argument("--plan", action="store_true")
    args = p.parse_args()
    if args.plan:
        print(plan(args.provider, args.collection, args.start, args.end))
        return 0
    if args.out is None:
        p.error("--out required unless --plan")
    report = run(args.out, args.provider, args.collection, args.start, args.end)
    print(json.dumps({k: report.get(k) for k in ("state", "returned", "reported_hits", "error_type", "receipt_sha256")}))
    return 2 if report["state"] == "UNKNOWN" else 0


if __name__ == "__main__":
    raise SystemExit(main())
