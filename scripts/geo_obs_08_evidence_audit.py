"""Read-only independent byte and semantic audit of frozen GEO-OBS evidence ZIPs."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

from geo_obs_ndsi_pilot import check_contrast

PINS = {
    "stac": (17324009571, 1345, "ec079dc300f7bbae3fa6760c9260f95ae9a8aaadeaf5025e927867d25a301de1",
             "stac-targeted-receipt.json", True),
    "crosswalk": (17324777512, 4626, "60858ffbae164e6aad6a0a51a2755b9b909ae590e6d4d25b9da1f9df3b78a03a",
                  "geo-obs-catalogue-crosswalk.json", False),
    "sar": (17325450834, 3974, "69f06bd9fdabb099dd79bd710eaf8c0a9df634c685a7c747627c6296965dbaaf",
            "geo-obs-sar-acquisition.json", False),
    "radiometry": (17323050605, 2431, "7a0315af7081908a45c84c65c3c8741631398ac332b9c17d6323b30ebfdf22a0",
                   "contrast.json", False),
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate receipt key")
        result[key] = value
    return result


def inspect_zip(raw, pin):
    aid, size, digest, member, ascii_only = pin
    if len(raw) != size or sha(raw) != digest:
        raise ValueError("frozen ZIP mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infos = archive.infolist()
        if len(infos) > 10 or sum(i.file_size for i in infos) > 512 * 1024:
            raise ValueError("unexpected archive support")
        if archive.testzip() is not None:
            raise ValueError("ZIP CRC mismatch")
        selected = [i for i in infos if not i.is_dir() and Path(i.filename).name == member]
        if len(selected) != 1:
            raise ValueError("missing or ambiguous receipt")
        content = archive.read(selected[0])
    report = json.loads(content, object_pairs_hook=unique)
    claimed = report.pop("sha256_receipt")
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=ascii_only,
                           allow_nan=False).encode()
    if sha(canonical) != claimed or report.get("ledger_eligible") is not False:
        raise ValueError("canonical receipt or isolation mismatch")
    report["sha256_receipt"] = claimed
    return content, report, {"artifact_id": aid, "zip_bytes": size, "zip_sha256": digest,
                             "receipt_sha256": claimed, "zip_crc_verified": True}


def audit():
    results = {}
    for key, pin in PINS.items():
        raw = subprocess.run(
            ["gh", "api", f"repos/bionic0x/meteoportinatx/actions/artifacts/{pin[0]}/zip"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=30
        ).stdout
        content, report, receipt = inspect_zip(raw, pin)
        if key == "stac":
            if report["status"] != "CATALOGUE_COMPLETE" or len(report["products"]) != 4:
                raise ValueError("targeted catalogue incomplete")
            receipt["product_statuses"] = {k: v["status"] for k, v in report["products"].items()}
        elif key == "crosswalk":
            expected = {"odata_exact": 24, "sar_explicit_references": 0,
                        "stac_exact": {"beta": 24, "legacy": 0}}
            if report["summary"] != expected or len(report["rows"]) != 24:
                raise ValueError("frozen crosswalk mismatch")
            receipt["summary"] = expected
        elif key == "sar":
            expected = {"expected": 16, "exact_clms_items": 16, "unique_candidate": 10,
                        "candidate_direction_consensus": 10, "explicit_parent_references": 0,
                        "clms_reported_direction": 0}
            if report["summary"] != expected or len(report["rows"]) != 16:
                raise ValueError("frozen SAR evidence mismatch")
            receipt["summary"] = expected
        else:
            contrast = check_contrast(content)
            receipt["status"] = contrast["status"]
            receipt["radiometry"] = contrast["assets"]["product_xml"]["radiometry"]
            receipt["band_matches"] = {
                k: contrast["assets"][k]["comparison"]["exact_matches"] for k in ("B03", "B11", "SCL")
            }
        results[key] = receipt
    return {"schema": "geo-obs-08-frozen-evidence-audit/1", "all_four_verified": True,
            "ledger_eligible": False, "scientific_skill_verified": False, "results": results}


def self_test():
    report = {"ledger_eligible": False, "status": "fixture"}
    report["sha256_receipt"] = sha(json.dumps(report, sort_keys=True, separators=(",", ":")).encode())
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("receipt.json", json.dumps(report))
    raw = buf.getvalue()
    pin = (1, len(raw), sha(raw), "receipt.json", True)
    _, decoded, receipt = inspect_zip(raw, pin)
    assert decoded == report and receipt["zip_crc_verified"]
    try:
        inspect_zip(raw + b"bad", pin)
    except ValueError:
        pass
    else:
        raise AssertionError("altered archive accepted")
    print("Frozen receipt hash, CRC, canonical content and isolation tests PASS")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if args.out is None:
        parser.error("--out required")
    report = audit()
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2, allow_nan=False)
    print(json.dumps(report, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
