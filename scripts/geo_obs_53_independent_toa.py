#!/usr/bin/env python3
"""Frozen independent acquisition catalogue; no S3 calls, no pixels, no promotion."""
import argparse
import io
import json
import re
import subprocess
import zipfile
from pathlib import Path
from urllib.parse import urlencode

from geo_obs_e1b_raster_probe import CATALOGUE, HTTP, canonical, sha, safe_error

ART = 17340095282
ZIP_SHA = "3f0775832606317f13d63893f0376cd80c3bc118671f3b4507d96cb919a8dab0"
RECEIPT_SHA = "7957361c8eb4884a0804c6b3112db325abce1da9a816def00b95536e7a07a78a"
CASES = {
    "T31TCH_01": "S2A_MSIL2A_20250101T104441_N0511_R008_T31TCH_20250101T163700",
    "T31TDG_04": "S2C_MSIL2A_20250401T104041_N0511_R008_T31TDG_20250401T162119",
}


def stem(name):
    match = re.fullmatch(r"(S2[A-C])_MSIL2A_(\d{8}T\d{6})_(N\d{4})_(R\d{3})_(T\w{5})_\d{8}T\d{6}(?:\.SAFE)?", name)
    if not match:
        raise ValueError("unexpected L2A identity")
    sat, sense, baseline, orbit, tile = match.groups()
    return f"{sat}_MSIL1C_{sense}_{baseline}_{orbit}_{tile}_"


def source():
    raw = subprocess.run(["gh", "api", f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"], stdout=subprocess.PIPE, check=True, timeout=30).stdout
    assert len(raw) == 4440 and sha(raw) == ZIP_SHA
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist() == ["seasonal-native.json"] and z.testzip() is None
        d = json.loads(z.read(z.namelist()[0]))
    assert d.pop("sha256_receipt") == RECEIPT_SHA == sha(canonical(d))
    assert not d["physical_validation"] and not d["ledger_eligible"]
    chosen = [x for x in d["cases"] if x["case"] in CASES]
    assert len(chosen) == len(CASES)
    for x in chosen:
        assert x["parent"]["name"] == CASES[x["case"]] and x["baseline"] == "05.11"
        q = x["diagnostic"]["thresholds"]["20"]["scl_and_clear_halo"]
        assert q["fn"] > 0 and q["tp"] > 0
    return chosen


def candidates(http, name):
    s = stem(name)
    filt = "Collection/Name eq 'SENTINEL-2' and startswith(Name,'" + s + "')"
    raw, _ = http.get(CATALOGUE + "/odata/v1/Products?" + urlencode({"$filter": filt, "$select": "Id,Name,S3Path,ContentDate,Online", "$top": 10}))
    d = json.loads(raw)
    rows = d["value"]
    assert 0 < len(rows) <= 3 and not d.get("@odata.nextLink") and not d.get("@OData.nextLink")
    for p in rows:
        assert re.fullmatch(s + r"\d{8}T\d{6}\.SAFE", p["Name"])
        assert p["S3Path"].startswith("/eodata/Sentinel-2/MSI/L1C/") and p["S3Path"].endswith("/" + p["Name"])
        assert p["ContentDate"]["Start"].replace("-", "")[:8] == s.split("_")[2][:8]
    assert len({p["Id"] for p in rows}) == len(rows)
    return sorted(rows, key=lambda x: x["Name"]), sha(raw)


def run():
    http = HTTP()
    out = {"schema": "geo-obs53-independent-toa-catalogue/1", "source_receipt_sha256": RECEIPT_SHA, "status": "PARTIAL_OR_BLOCKED", "cases": {}, "exact_l1c_parent_verified": False, "native_pixels_acquired": False, "physical_validation": False, "ledger_eligible": False}
    try:
        for x in source():
            rows, raw_sha = candidates(http, x["parent"]["name"])
            out["cases"][x["case"]] = {"l2a": x["parent"]["name"], "bounds": x["parent"]["case"][5], "sensing_time": x["sensing_time"], "candidates": rows, "catalogue_response_sha256": raw_sha, "selection_sha256": sha(canonical(rows)), "required_next": "restore L2A tile XML and verify exact L1C_TILE_ID, sensing time, CRS and native origin before protected bands"}
        assert set(out["cases"]) == set(CASES)
        out["status"] = "CATALOGUE_CANDIDATES_VERIFIED"
    except Exception as e:
        out.update(safe_error(e))
    out.update(provider_requests=http.requests, provider_bytes=http.transferred)
    assert http.requests <= 4 and http.transferred <= 1048576
    out["sha256_receipt"] = sha(canonical(out))
    return out


def selftest():
    assert stem(CASES["T31TCH_01"]) == "S2A_MSIL1C_20250101T104441_N0511_R008_T31TCH_"
    assert stem(CASES["T31TDG_04"]) == "S2C_MSIL1C_20250401T104041_N0511_R008_T31TDG_"
    try:
        stem("S2A_wrong")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid name accepted")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if a.self_test:
        selftest()
    else:
        if not a.out:
            p.error("output required")
        d = run()
        with a.out.open("xb") as f:
            f.write(canonical(d))
        print(d["status"], d["provider_requests"], d["provider_bytes"])
        raise SystemExit(0 if d["status"] == "CATALOGUE_CANDIDATES_VERIFIED" else 2)
