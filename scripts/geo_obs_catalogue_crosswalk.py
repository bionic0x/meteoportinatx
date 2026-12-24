#!/usr/bin/env python3
"""Exact frozen OData/STAC crosswalk; public metadata only, no guessed SAR lineage."""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import HTTPError, URLError

ODATA = "https://catalogue.dataspace.copernicus.eu/odata/v1"
ENDPOINTS = {"legacy": "https://stac.dataspace.copernicus.eu/v1",
             "beta": "https://stac.opensearch.dataspace.copernicus.eu/v1"}
COLLECTIONS = {
    "FSC": "clms_wsi_fractional-snow-cover_europe_utm_20m_daily_v2",
    "GFSC": "clms_wsi_gap-filled-fractional-snow-cover_europe_utm_60m_daily_v1",
    "SWS": "clms_wsi_sar-wet-snow_europe_utm_60m_daily_v2",
    "WDS": "clms_wsi_wet-dry-snow_europe_utm_60m_daily_v2"}
MANIFESTS = ("e1b-spatial-samples-20261219.json", "e1b-spatial-complement-20261219.json",
             "e1b-fsc-paired-20261219.json")
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
S1 = re.compile(r"S1[A-D]_IW_GRD[A-Z0-9_]+_\d{8}T\d{6}_\d{8}T\d{6}_[A-Z0-9_]+(?:\.SAFE)?")
MAX_REQUESTS = 42
# Declared before any comparison: about 1 m of latitude, far below the 20 m native pixel.
GEOMETRY_TOLERANCE_DEG = 1e-5
TIME_TOLERANCE_S = 1.0
MISSING = {(True, True): "MISSING_BOTH", (True, False): "MISSING_ODATA", (False, True): "MISSING_STAC"}
MAX_BYTES = 2 * 1024 * 1024


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "redirect blocked", headers, fp)


class Client:
    def __init__(self):
        self.opener = build_opener(NoRedirect())
        self.telemetry = []

    def get(self, url):
        if not any(url.startswith(root + "/") for root in (ODATA, *ENDPOINTS.values())):
            raise ValueError("unapproved endpoint")
        if len(self.telemetry) >= MAX_REQUESTS:
            raise ValueError("request cap")
        row = {"host": urlsplit(url).hostname, "path": urlsplit(url).path, "request_sha256": digest(url.encode())}
        self.telemetry.append(row)
        try:
            with self.opener.open(Request(url, headers={"Accept": "application/json",
                                  "User-Agent": "MeteoPortinatx-GEO-OBS/0.8"}), timeout=12) as res:
                row["http_status"] = res.status
                raw = res.read(MAX_BYTES + 1)
            row.update(bytes=len(raw), sha256_response=digest(raw))
            if len(raw) > MAX_BYTES:
                raise ValueError("response cap")
            return json.loads(raw)
        except HTTPError as exc:
            row["http_status"] = exc.code
        except (URLError, OSError, ValueError) as exc:
            row["error_type"] = type(exc).__name__
        return None


def load_samples(root):
    rows = []
    hashes = {}
    for filename in MANIFESTS:
        raw = (root / filename).read_bytes()
        hashes[filename] = digest(raw)
        for row in json.loads(raw)["samples"]:
            product = row.get("product", "FSC")
            if product not in COLLECTIONS or not UUID.fullmatch(row["id"]) or not row["name"].startswith("CLMS_WSI_" + product + "_"):
                raise ValueError("invalid frozen sample")
            rows.append({"product": product, "id": row["id"], "name": row["name"]})
    if len(rows) != 24 or len({r["id"] for r in rows}) != 24:
        raise ValueError("unexpected frozen cohort")
    return rows, hashes


def attrmap(product):
    return {str(a.get("Name", "")).lower(): a.get("Value") for a in product.get("Attributes", [])}


def parent_refs(item, attrs=None):
    """Only explicit parent metadata fields/derived_from links, not arbitrary name regex scans."""
    props = item.get("properties", {})
    values = [props.get(k) for k in ("sourceProduct", "source_product", "s1:source_product", "processing:source_products")]
    if attrs:
        values += [attrs.get(k) for k in ("sourceproduct", "sourceproducts", "parentproduct")]
    for link in item.get("links", []):
        if link.get("rel") == "derived_from":
            values.extend((link.get("title"), urlsplit(link.get("href", "")).path.rstrip("/").split("/")[-1]))
    names = set()
    for v in values:
        for x in v if isinstance(v, list) else [v]:
            if isinstance(x, str) and S1.fullmatch(x):
                names.add(x.removesuffix(".SAFE"))
    return sorted(names)


def match(item, row, collection):
    if item.get("collection") != collection:
        return False
    props = item.get("properties", {})
    name_fields = (item.get("id"), props.get("title"), props.get("product:name"),
                   props.get("product:identifier"), props.get("_private.product_name"))
    return row["name"] in name_fields or item.get("id") == row["id"]


def vertices(geometry):
    """Vertices of a GeoJSON Polygon/MultiPolygon, or None if absent or unusable."""
    if not isinstance(geometry, dict) or geometry.get("type") not in ("Polygon", "MultiPolygon"):
        return None
    try:
        polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
        points = {(float(p[0]), float(p[1])) for poly in polygons for ring in poly for p in ring}
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    if len(points) < 3 or not all(math.isfinite(x) and math.isfinite(y) and abs(x) <= 180 and abs(y) <= 90
                                  for x, y in points):
        return None
    return sorted(points)


def compare_geometry(odata, stac, tolerance=GEOMETRY_TOLERANCE_DEG):
    """Vertex sets and bounding boxes in degrees; order and closing vertex are irrelevant.

    A missing or unusable footprint is counted as missing, never as equal or different."""
    a, b = vertices(odata), vertices(stac)
    if a is None or b is None:
        return {"status": MISSING[a is None, b is None], "max_vertex_deg": None, "max_bbox_deg": None}

    def far(p, q):
        return max(min(max(abs(x - u), abs(y - v)) for u, v in q) for x, y in p)

    def box(p):
        return [f(x[i] for x in p) for f in (min, max) for i in (0, 1)]
    vertex = max(far(a, b), far(b, a))
    bbox = max(abs(x - y) for x, y in zip(box(a), box(b)))
    status = ("EQUAL_WITHIN_TOLERANCE" if vertex <= tolerance else
              "BBOX_EQUAL_VERTICES_DIFFER" if bbox <= tolerance else "DIFFERENT")
    return {"status": status, "max_vertex_deg": vertex, "max_bbox_deg": bbox}


def instant(value):
    try:
        t = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return t if t.tzinfo else None


def compare_time(content_date, props, tolerance=TIME_TOLERANCE_S):
    """OData ContentDate against STAC start/end. A lone STAC datetime only stands for the end
    of a product that OData also declares instantaneous; otherwise the end stays missing."""
    content_date, props = content_date or {}, props or {}
    odata = {k: instant(content_date.get(k.capitalize())) for k in ("start", "end")}
    single = instant(props.get("datetime"))
    stac = {"start": instant(props.get("start_datetime")) or single, "end": instant(props.get("end_datetime"))}
    if stac["end"] is None and odata["start"] is not None and odata["start"] == odata["end"]:
        stac["end"] = single
    out = {}
    for k in ("start", "end"):
        a, b = odata[k], stac[k]
        delta = None if a is None or b is None else abs((a - b).total_seconds())
        out[k] = {"status": MISSING[a is None, b is None] if delta is None else
                  "EQUAL_WITHIN_TOLERANCE" if delta <= tolerance else "DIFFERENT", "abs_difference_s": delta}
    return out


def tally(values):
    return {k: values.count(k) for k in sorted(set(values))}


def exact_odata(client, rows):
    filt = " or ".join("Id eq " + x["id"] for x in rows)
    d = client.get(ODATA + "/Products?" + urlencode({"$filter": filt, "$expand": "Attributes", "$top": 30}))
    if not isinstance(d, dict) or not isinstance(d.get("value"), list):
        return {}, "ERROR"
    if d.get("@odata.nextLink") or d.get("@OData.nextLink"):
        return {}, "TRUNCATED"
    got = {}
    for x in d["value"]:
        if x.get("Id") in got:
            return {}, "DUPLICATE"
        got[x.get("Id")] = x
    return got, "COMPLETE"


def get_parent(client, name):
    f = "Collection/Name eq 'SENTINEL-1' and (Name eq '" + name + "' or Name eq '" + name + ".SAFE')"
    d = client.get(ODATA + "/Products?" + urlencode({"$filter": f, "$expand": "Attributes", "$top": 2}))
    if not isinstance(d, dict) or not isinstance(d.get("value"), list) or len(d["value"]) != 1 or d.get("@odata.nextLink") or d.get("@OData.nextLink"):
        return {"name": name, "status": "UNVERIFIED"}
    x = d["value"][0]
    if x.get("Name") not in (name, name + ".SAFE"):
        return {"name": name, "status": "UNVERIFIED"}
    attrs = attrmap(x)
    orbit = {"ASCENDING": "ASC", "DESCENDING": "DESC", "ASC": "ASC", "DESC": "DESC"}.get(str(attrs.get("orbitdirection")).upper(), "UNKNOWN")
    return {"name": name, "status": "EXPLICIT_REFERENCE_CATALOGUE_VERIFIED", "id": x.get("Id"),
            "orbit_direction_of_parent": orbit, "relative_orbit_of_parent": attrs.get("relativeorbitnumber"),
            "content_date": x.get("ContentDate")}


def run(root, client):
    rows, hashes = load_samples(root)
    controls = []
    results = []
    for product, col in COLLECTIONS.items():
        group = [x for x in rows if x["product"] == product]
        od, od_status = exact_odata(client, group)
        items = {}
        for kind, endpoint in ENDPOINTS.items():
            # No AOI or datetime filter: exact frozen names and UUIDs, not an ambiguous nominal time.
            query = urlencode({"collections": col, "ids": ",".join(v for x in group for v in (x["name"], x["id"])), "limit": 50})
            d = client.get(endpoint + "/search?" + query)
            feat = d.get("features") if isinstance(d, dict) else None
            if not isinstance(feat, list):
                items[kind] = ([], "ERROR")
            elif any(x.get("rel") == "next" for x in d.get("links", [])):
                items[kind] = (feat, "TRUNCATED")
            else:
                items[kind] = (feat, "COMPLETE")
            ctrl = client.get(endpoint + "/collections/" + quote(col, safe="") + "/items?limit=1")
            controls.append({"endpoint": kind, "product": product,
                             "unfiltered_items": len(ctrl["features"]) if isinstance(ctrl, dict) and isinstance(ctrl.get("features"), list) else None,
                             "search_status": items[kind][1], "search_returned": len(items[kind][0])})
            if items[kind][1] == "COMPLETE" and not items[kind][0]:
                direct = client.get(endpoint + "/collections/" + quote(col, safe="") + "/items/" + quote(group[0]["name"], safe=""))
                if isinstance(direct, dict) and direct.get("type") == "Feature":
                    items[kind][0].append(direct)
                    controls[-1]["direct_probe"] = "FEATURE"
                else:
                    controls[-1]["direct_probe"] = "NOT_RETURNED"
        for row in group:
            x = od.get(row["id"], {})
            od_match = x.get("Name") == row["name"]
            rr = {**row, "odata_status": "EXACT" if od_match else ("NOT_RETURNED" if od_status == "COMPLETE" else od_status),
                  "odata_content_date": x.get("ContentDate") if od_match else None,
                  "odata_online": x.get("Online") if od_match else None,
                  "odata_footprint": x.get("GeoFootprint") if od_match else None, "stac": {}}
            refs = set(parent_refs({}, attrmap(x))) if od_match else set()
            for kind, (features, status) in items.items():
                matches = [z for z in features if match(z, row, col)]
                rr["stac"][kind] = {"status": "EXACT_IDENTITY" if len(matches) == 1 else ("AMBIGUOUS" if matches else ("NOT_RETURNED" if status == "COMPLETE" else status)),
                                    "item_ids": [z.get("id") for z in matches],
                                    "search_complete": status == "COMPLETE"}
                single = matches[0] if len(matches) == 1 else {}
                rr["stac"][kind].update(
                    footprint=single.get("geometry"),
                    geometry=compare_geometry(rr["odata_footprint"], single.get("geometry")),
                    time=compare_time(rr["odata_content_date"], single.get("properties")))
                if len(matches) == 1:
                    refs.update(parent_refs(matches[0]))
                    props = matches[0].get("properties", {})
                    rr["stac"][kind]["catalogue_datetime"] = props.get("datetime")
            if product in ("SWS", "WDS"):
                rr["explicit_s1_references"] = sorted(refs)
                rr["orbit_direction"] = "UNKNOWN"
                rr["lineage_status"] = "EXPLICIT_REFERENCES_PENDING" if refs else "NO_EXPLICIT_PARENT_REFERENCE"
            results.append(rr)
    names = sorted({n for row in results for n in row.get("explicit_s1_references", [])})
    parents = {name: get_parent(client, name) for name in names[:8]}
    for row in results:
        if row["product"] in ("SWS", "WDS"):
            refs = row["explicit_s1_references"]
            row["parent_catalogue_evidence"] = [parents.get(name, {"name": name, "status": "CAP_NOT_QUERIED"}) for name in refs]
            # Even explicit reference verification does not establish a complete source set.
            if refs and all(p["status"] == "EXPLICIT_REFERENCE_CATALOGUE_VERIFIED" for p in row["parent_catalogue_evidence"]):
                row["lineage_status"] = "EXPLICIT_REFERENCES_VERIFIED_COMPLETENESS_UNKNOWN"
    report = {"schema": "geo-obs-catalogue-crosswalk/0.2", "ledger_eligible": False,
              "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
              "manifest_sha256": hashes, "expected": 24, "rows": results, "controls": controls,
              "telemetry": client.telemetry,
              "tolerance": {"geometry_deg": GEOMETRY_TOLERANCE_DEG, "time_s": TIME_TOLERANCE_S},
              "gate": "DIAGNOSTIC_ONLY", "note": "NOT_RETURNED is not proof of absence. SAR orbit remains unknown without complete explicit lineage."}
    report["summary"] = {"odata_exact": sum(x["odata_status"] == "EXACT" for x in results),
                         "stac_exact": {k: sum(x["stac"][k]["status"] == "EXACT_IDENTITY" for x in results) for k in ENDPOINTS},
                         "geometry": {k: tally([x["stac"][k]["geometry"]["status"] for x in results]) for k in ENDPOINTS},
                         "time": {k: {e: tally([x["stac"][k]["time"][e]["status"] for x in results])
                                      for e in ("start", "end")} for k in ENDPOINTS},
                         "sar_explicit_references": sum(bool(x.get("explicit_s1_references")) for x in results)}
    report["sha256_receipt"] = digest(json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode())
    return report


def self_test():
    row = {"name": "CLMS_WSI_SWS_EXAMPLE", "id": "test"}
    assert match({"collection": "x", "id": row["name"]}, row, "x")
    assert not match({"collection": "y", "id": row["name"]}, row, "x")
    assert parent_refs({"properties": {"title": "S1D_IW_GRDH_1SDV_20261217T174600_20261217T174625_000001_000001_AAAA"}}) == []
    name = "S1D_IW_GRDH_1SDV_20261217T174600_20261217T174625_000001_000001_AAAA"
    assert parent_refs({"links": [{"rel": "derived_from", "title": name}]}) == [name]
    print("Exact identity and explicit-parent-only regression PASS")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--root", type=Path, default=Path("docs/datos/geo-obs"))
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not a.out:
        p.error("--out required")
    report = run(a.root, Client())
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
        f.write("\n")
    print(json.dumps(report["summary"], sort_keys=True))
    return 0 if report["summary"]["odata_exact"] == 24 and max(report["summary"]["stac_exact"].values()) == 24 else 2


if __name__ == "__main__":
    raise SystemExit(main())
