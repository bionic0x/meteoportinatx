#!/usr/bin/env python3
"""Exact Sentinel-2 SAFE parent metadata and bounded native JP2 window audit.
No openEO jobs, no raw raster publication, no automatic ledger admission.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
import urllib.parse
import uuid
import xml.etree.ElementTree as ET

from geo_obs_e1b_raster_probe import CATALOGUE, HTTP, canonical, now, safe_error, sha, s3_client
from geo_obs_transport import Asset, S3Asset

PRODUCT = "S2C_MSIL2A_20261215T105451_N0513_R051_T31TCH_20261215T123544"
BOUNDS = (390840, 4711460, 391040, 4711660)
RES = {"B03": 10, "B11": 20, "SCL": 20}
OUTPUT_SHA256 = "f1fd37c96c8ebae9c8afb3e6eba4e8735369f39e6d45139a8c9492a401dd624a"
OUTPUT_BAND_SHA = {
    "B03": "21cd1fc09142b84a36194502615b9cbd7d51543d46f99faf7a851090203b8b20",
    "B11": "a91a950954a1af59dfd1a1c12220ca3cc1503c88f7e91372b87b334e90aab70e",
    "SCL": "e5a20cf84fcb898916c105cffc326f84b7d3a447977a5b3c1bce003421b88cd5",
}
MAX_XML = 2 * 1024 * 1024
# One explicit repeat of the exact 50519621394 inventory, not a general fallback.
PINNED_FULL_CAP = 170_000_000
PINNED_PARENT_ID = "7926a715-ebf4-4190-8e21-b691461f638b"
PINNED_SIZES = {"product_xml": 53722, "tile_xml": 626445,
                "B03": 131282335, "B11": 33752636, "SCL": 3657289}
PINNED_GRANULE = "L2A_T31TCH_A011890_20261215T105525"

def validate_pinned_inventory(parent, roles):
    if parent["id"] != PINNED_PARENT_ID or set(roles) != set(PINNED_SIZES):
        raise ValueError("pinned full-read parent/roles mismatch")
    prefix = parent["s3_path"].removeprefix("/eodata/") + "/"
    paths = {"product_xml": "MTD_MSIL2A.xml",
             "tile_xml": f"GRANULE/{PINNED_GRANULE}/MTD_TL.xml"}
    for role, res in RES.items():
        paths[role] = f"GRANULE/{PINNED_GRANULE}/IMG_DATA/R{res}m/T31TCH_20261215T105451_{role}_{res}m.jp2"
    for role, item in roles.items():
        if item["size"] != PINNED_SIZES[role] or item["key"] != prefix + paths[role]:
            raise ValueError("pinned full-read object mismatch")

def stream_full_object(client, http, item, path):
    """Explicit, preflight-pinned full read to a private temporary file."""
    size = item["size"]
    if type(size) is not int or size <= 0 or http.transferred + size > PINNED_FULL_CAP:
        raise ValueError("pinned experiment byte budget")
    if http.requests + 2 > 180:
        raise ValueError("pinned experiment request budget")
    http.requests += 1
    head = client.head_object(Bucket="eodata", Key=item["key"])
    etag = head.get("ETag")
    if head.get("ResponseMetadata", {}).get("HTTPStatusCode") != 200 or head.get("ContentLength") != size or not etag:
        raise ValueError("pinned full object identity mismatch")
    http.requests += 1
    response = client.get_object(Bucket="eodata", Key=item["key"], IfMatch=etag)
    body = response["Body"]
    digest = hashlib.sha256()
    remaining = size
    try:
        if (response.get("ResponseMetadata", {}).get("HTTPStatusCode") != 200
            or response.get("ETag") != etag or response.get("ContentLength") != size
            or response.get("ContentEncoding", "identity") != "identity"):
            raise ValueError("pinned full response identity mismatch")
        with path.open("xb") as out:
            while remaining:
                n = min(1024 * 1024, remaining)
                chunk = body.read(n)
                http.transferred += len(chunk)
                if not chunk or len(chunk) > n or http.transferred > PINNED_FULL_CAP:
                    raise ValueError("pinned full response truncated or oversized")
                out.write(chunk)
                digest.update(chunk)
                remaining -= len(chunk)
        if path.stat().st_size != size:
            raise ValueError("pinned local size mismatch")
    finally:
        body.close()
    return {"transport_mode": "EXPLICIT_PINNED_FULL_ASSET",
            "endpoint_kind": "cdse_s3", "declared_size_bytes": size,
            "bytes_transferred": size, "http_statuses": [200],
            "sha256_full_asset": digest.hexdigest(), "partial_transfer": False}


def lookup(http):
    filt = f"Collection/Name eq 'SENTINEL-2' and (Name eq '{PRODUCT}' or Name eq '{PRODUCT}.SAFE')"
    raw, _ = http.get(CATALOGUE + "/odata/v1/Products?" + urllib.parse.urlencode(
        {"$filter": filt, "$select": "Id,Name,S3Path,ContentDate,Online", "$top": 2}))
    result = json.loads(raw)
    items = result.get("value", [])
    if len(items) != 1 or result.get("@odata.nextLink") or result.get("@OData.nextLink"):
        raise ValueError("ambiguous or missing exact parent")
    p = items[0]
    pid = str(uuid.UUID(p["Id"]))
    path = p.get("S3Path")
    if p.get("Name") not in (PRODUCT, PRODUCT + ".SAFE") or p.get("Online") is not True:
        raise ValueError("parent not exact or not online")
    if not isinstance(path, str) or not path.startswith("/eodata/Sentinel-2/") or path.split("/")[-1] not in (PRODUCT, PRODUCT + ".SAFE"):
        raise ValueError("unexpected catalogue S3Path")
    parts = path.strip("/").split("/")
    if any(v in ("", ".", "..") for v in parts):
        raise ValueError("invalid path")
    return {"id": pid, "name": p["Name"], "s3_path": path,
            "catalogue_content_date": p.get("ContentDate"),
            "catalogue_response_sha256": sha(raw)}

def inventory(client, http, parent):
    prefix = parent["s3_path"].removeprefix("/eodata/") + "/"
    http.requests += 1
    response = client.list_objects_v2(Bucket="eodata", Prefix=prefix, MaxKeys=200)
    if response.get("ResponseMetadata", {}).get("HTTPStatusCode") != 200 or response.get("IsTruncated"):
        raise ValueError("bounded exact prefix listing incomplete")
    items = response.get("Contents", [])
    if not 0 < len(items) <= 200:
        raise ValueError("unexpected inventory")
    for item in items:
        key = item.get("Key")
        if not isinstance(key, str) or not key.startswith(prefix) or type(item.get("Size")) is not int:
            raise ValueError("invalid object identity")
    wanted = {"product_xml": lambda p: p == "MTD_MSIL2A.xml",
              "tile_xml": lambda p: bool(re.fullmatch(r"GRANULE/[^/]+/MTD_TL\.xml", p))}
    for band, res in RES.items():
        wanted[band] = lambda p, band=band, res=res: bool(re.fullmatch(
            rf"GRANULE/[^/]+/IMG_DATA/R{res}m/T31TCH_20261215T105451_{band}_{res}m\.jp2", p))
    roles = {}
    for role, match in wanted.items():
        candidates = [i for i in items if match(i["Key"][len(prefix):])]
        if len(candidates) != 1:
            raise ValueError("missing or ambiguous exact role " + role)
        i = candidates[0]
        if i["Size"] <= 0:
            raise ValueError("empty object")
        roles[role] = {"key": i["Key"], "size": i["Size"]}
    granules = {v["key"][len(prefix):].split("/")[1] for k, v in roles.items() if k != "product_xml"}
    if len(granules) != 1:
        raise ValueError("inconsistent native granule")
    return roles

def asset_for(client, http, item):
    backend = S3Asset(client, "eodata", item["key"], item["size"], http)
    return Asset(backend, "", None, item["size"], "cdse_s3")

def xml_root(raw):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("unexpected XML declaration")
    root = ET.fromstring(raw)
    for n in root.iter():
        n.tag = n.tag.rsplit("}", 1)[-1]
    return root

def one_text(root, name):
    values = {n.text.strip() for n in root.iter(name) if n.text and n.text.strip()}
    if len(values) != 1:
        raise ValueError("missing or ambiguous XML field " + name)
    return values.pop()

def read_xml(client, http, item):
    if item["size"] > MAX_XML:
        raise ValueError("XML exceeds bounded cap")
    asset = asset_for(client, http, item)
    raw = asset.reader.read()
    if len(raw) != item["size"]:
        raise ValueError("incomplete XML")
    return xml_root(raw), {"sha256_xml": sha(raw), "bytes": len(raw), "transfer_evidence": asset.transfer_evidence()}

def radiometry(root):
    q = float(one_text(root, "BOA_QUANTIFICATION_VALUE"))
    if not math.isfinite(q) or q <= 0:
        raise ValueError("invalid quantification")
    mapping = {}
    for n in root.iter("Spectral_Information"):
        band, bid = n.get("physicalBand"), n.get("bandId")
        if band in ("B3", "B03", "B11"):
            band = "B03" if band in ("B3", "B03") else "B11"
            if bid is None or band in mapping:
                raise ValueError("ambiguous band id")
            mapping[band] = bid
    if set(mapping) != {"B03", "B11"}:
        raise ValueError("missing native band-id mapping")
    offsets = {}
    for band, bid in mapping.items():
        values = [float(n.text) for n in root.iter("BOA_ADD_OFFSET") if n.get("band_id") == bid]
        if len(values) != 1 or not math.isfinite(values[0]):
            raise ValueError("invalid native offset")
        offsets[band] = values[0]
    return {"boa_quantification_value": q, "band_ids": mapping, "boa_add_offset": offsets,
            "processing_baseline": one_text(root, "PROCESSING_BASELINE")}

def read_native_window(ds, role):
    import numpy as np
    from rasterio.windows import from_bounds
    res = RES[role]
    if ds.crs is None or ds.crs.to_epsg() != 32631 or ds.count != 1 or tuple(ds.res) != (res, res):
        raise ValueError("native CRS/resolution mismatch")
    if ds.transform.b != 0 or ds.transform.d != 0 or ds.transform.a != res or ds.transform.e != -res:
        raise ValueError("unexpected pixel orientation")
    w = from_bounds(*BOUNDS, ds.transform)
    vals = (w.col_off, w.row_off, w.width, w.height)
    if any(abs(v-round(v)) > 1e-6 for v in vals):
        raise ValueError("pilot not aligned to native grid")
    w = w.round_offsets().round_lengths()
    if w.col_off < 0 or w.row_off < 0 or w.col_off+w.width > ds.width or w.row_off+w.height > ds.height:
        raise ValueError("window outside native raster")
    arr = ds.read(1, window=w)
    if arr.shape != (200//res, 200//res) or not np.issubdtype(arr.dtype, np.integer):
        raise ValueError("unexpected native array")
    return arr, {"native_resolution_m": res, "native_window_shape": list(arr.shape),
                 "window": list(vals), "dtype": str(arr.dtype), "driver": ds.driver}

def native_array(client, http, role, item, pinned_full=False):
    import rasterio
    if pinned_full:
        if item["size"] != PINNED_SIZES[role]:
            raise ValueError("pinned JP2 size mismatch")
        with tempfile.TemporaryDirectory(prefix="geo-obs-s2-") as tmp:
            local = Path(tmp) / "native.jp2"
            evidence = stream_full_object(client, http, item, local)
            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_PAM_ENABLED="NO", GDAL_NUM_THREADS="1"):
                with rasterio.open(local) as ds:
                    arr, info = read_native_window(ds, role)
            evidence["sha256_window_array_by_domain"] = {"pilot_native_int32_le": array_sha(arr)}
            info["transfer_evidence"] = evidence
            return arr, info
    a = asset_for(client, http, item)
    def opener(path, mode="rb"):
        if str(path).split("/")[-1] != "native.jp2" or "w" in mode:
            raise FileNotFoundError("no sidecar access")
        a.reader.seek(0)
        return a.reader
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_PAM_ENABLED="NO"):
        with rasterio.open("native.jp2", opener=opener) as ds:
            arr, info = read_native_window(ds, role)
    info["transfer_evidence"] = a.transfer_evidence({"pilot_native_int32_le": array_sha(arr)})
    return arr, info

def array_sha(arr):
    import numpy as np
    return sha(np.asarray(arr, dtype="<i4", order="C").tobytes())

def compare(role, arr, meta, expected):
    import numpy as np
    raw = np.asarray(arr, dtype=np.int64)
    if RES[role] == 20:
        raw = np.repeat(np.repeat(raw, 2, axis=0), 2, axis=1)
    if raw.shape != (20, 20):
        raise ValueError("invalid comparison grid")
    candidates = {"native_dn": raw}
    if role != "SCL" and meta is not None:
        offset = meta["boa_add_offset"][role]
        q = meta["boa_quantification_value"]
        # The candidates are diagnostic hypotheses, not a priori corrections.
        valid = raw != 0
        harmonized = (raw + offset) * (10000 / q)
        if np.all(valid) and np.all(harmonized == np.rint(harmonized)):
            candidates["harmonized_reflectance_times_10000"] = np.rint(harmonized)
            candidates["harmonized_clipped_at_zero"] = np.maximum(0, np.rint(harmonized))
    hashes = {name: array_sha(a) for name, a in candidates.items()}
    matches = [name for name, h in hashes.items() if h == expected]
    return {"expected_output_sha256_int32_le": expected, "candidate_sha256_int32_le": hashes,
            "exact_matches": matches, "status": "EXACT_MATCH" if matches else "NO_EXACT_MATCH",
            "native_nodata_zero_count": int(np.count_nonzero(arr == 0))}

def run(authenticated, pinned_full=False):
    http = HTTP()
    report = {"schema": "geo-obs-s2-native-contrast/0.1", "executed_utc": now(),
              "github_commit": os.getenv("GITHUB_SHA"), "github_run_id": os.getenv("GITHUB_RUN_ID"),
              "product": PRODUCT, "output_sha256": OUTPUT_SHA256, "ledger_eligible": False,
              "qa_audited": False, "openEO_processing_jobs": 0, "assets": {}, "status": "UNKNOWN",
              "execution_mode": "EXPLICIT_PINNED_FULL" if pinned_full else "BOUNDED_RANGE",
              "total_byte_cap": PINNED_FULL_CAP if pinned_full else 64 * 1024 * 1024}
    try:
        parent = lookup(http)
        report["parent"] = parent
        report["status"] = "CATALOGUE_VERIFIED"
        if authenticated:
            client = s3_client("official_default")
            if client is None:
                raise ValueError("missing approved S3 credentials")
            roles = inventory(client, http, parent)
            report["inventory"] = roles
            if pinned_full:
                validate_pinned_inventory(parent, roles)
            meta = None
            for role in ("product_xml", "tile_xml", "B03", "B11", "SCL"):
                row = {"status": "UNKNOWN"}
                report["assets"][role] = row
                try:
                    if role.endswith("_xml"):
                        root, info = read_xml(client, http, roles[role])
                        row.update(info)
                        if role == "product_xml":
                            decoded = radiometry(root)
                            if decoded["processing_baseline"] != "05.13":
                                raise ValueError("native baseline mismatch")
                            meta = decoded
                            row["radiometry"] = meta
                        else:
                            row["tile_id"] = one_text(root, "TILE_ID")
                            if "T31TCH" not in row["tile_id"]:
                                raise ValueError("native tile mismatch")
                            row["tile_sensing_time"] = one_text(root, "SENSING_TIME")
                        row["status"] = "XML_READ"
                    else:
                        arr, info = native_array(client, http, role, roles[role], pinned_full)
                        row.update(info)
                        row["comparison"] = compare(role, arr, meta, OUTPUT_BAND_SHA[role])
                        row["status"] = "WINDOW_READ"
                except Exception as e:
                    row.update(status="ERROR", **safe_error(e))
            complete = all(report["assets"][k]["status"] == ("XML_READ" if k.endswith("_xml") else "WINDOW_READ") for k in roles)
            matched = complete and all(report["assets"][k]["comparison"]["exact_matches"] for k in RES)
            report["status"] = "EXACT_CONTRAST" if matched else "WINDOWS_READ_NOT_MATCHED" if complete else "PARTIAL"
    except Exception as e:
        report.update(status="ERROR", **safe_error(e))
    report.update(http_bytes_received=http.transferred, http_requests=http.requests)
    report["sha256_receipt"] = sha(canonical(report))
    return report

def self_test():
    import numpy as np
    xml = b'<r><BOA_QUANTIFICATION_VALUE>10000</BOA_QUANTIFICATION_VALUE><PROCESSING_BASELINE>05.13</PROCESSING_BASELINE><Spectral_Information physicalBand="B3" bandId="2"/><Spectral_Information physicalBand="B11" bandId="11"/><BOA_ADD_OFFSET band_id="2">-1000</BOA_ADD_OFFSET><BOA_ADD_OFFSET band_id="11">-1000</BOA_ADD_OFFSET></r>'
    meta = radiometry(xml_root(xml))
    a = np.full((10,10), 1500, dtype=np.uint16)
    expected = array_sha(np.full((20,20),500))
    c = compare("B11", a, meta, expected)
    assert c["exact_matches"] == ["harmonized_reflectance_times_10000","harmonized_clipped_at_zero"]
    a[0,0] = 0
    assert compare("B11",a,meta,expected)["status"] == "NO_EXACT_MATCH"
    assert compare("SCL",np.full((10,10),11),None,array_sha(np.full((20,20),11)))["exact_matches"] == ["native_dn"]
    # Full reader uses a fake object only; real execution still requires the exact pinned inventory.
    import io
    class Fake:
        def head_object(self, **kw):
            return {"ResponseMetadata": {"HTTPStatusCode": 200}, "ContentLength": 3, "ETag": "test"}
        def get_object(self, **kw):
            assert kw["IfMatch"] == "test"
            return {"ResponseMetadata": {"HTTPStatusCode": 200}, "ContentLength": 3, "ETag": "test", "Body": io.BytesIO(b"abc")}
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "fixture"
        counter = HTTP()
        receipt = stream_full_object(Fake(), counter, {"key": "fixture", "size": 3}, target)
        assert target.read_bytes() == b"abc" and receipt["sha256_full_asset"] == sha(b"abc")
        assert counter.transferred == 3 and counter.requests == 2
        try:
            stream_full_object(Fake(), counter, {"key": "fixture", "size": PINNED_FULL_CAP}, target)
        except ValueError:
            pass
        else:
            raise AssertionError("full read cap not enforced")
    print("S2 native contrast synthetic checks passed")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--authenticated", action="store_true")
    parser.add_argument("--pinned-full", action="store_true", help="Explicit exact SAFE inventory experiment; never fallback automatically")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.pinned_full and (not args.authenticated or args.self_test):
        parser.error("--pinned-full requires authenticated non-test execution")
    if args.self_test:
        self_test()
        return 0
    if args.out is None or args.out.exists():
        parser.error("--out must be a new file")
    report = run(args.authenticated, args.pinned_full)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
        f.write("\n")
    print("S2 native contrast:", report["status"])
    return 0 if report["status"] in ("CATALOGUE_VERIFIED", "EXACT_CONTRAST") else 2

if __name__ == "__main__":
    raise SystemExit(main())
