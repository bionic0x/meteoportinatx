"""Reconcile owner-retrieved Alice originals with native CDS request identities.

No CDS client, network requests to CDS, or invented remote job IDs.
"""
import argparse
import io
import json
import os
from pathlib import Path
import tempfile
import zipfile

import copernicus_native as cds

ROOT = "1D7toYWSe_ta-45Y8OCv1SN2RvDLopO1w"
COMPLETE = "ALICE_OWNER_ORIGINALS_COMPLETE.zip"
HANDOFF = "ALICE_OWNER_ORIGINALS_NATIVE_HANDOFF.zip"
MAX_BUNDLE = 32 * 1024**2
SOURCE_STATUS = "GRIB_FRAMING_COUNT_AND_HASH_OK_SEMANTIC_QC_PENDING"


def expected():
    return {f"ALICE_ERA5L_{q['year']}{q['month']}_{q['day'][0]}-{q['day'][-1]}": q
            for q in cds.plan("alice")}


def inspect_bundle(raw):
    if not 0 < len(raw) <= MAX_BUNDLE:
        raise ValueError("bundle size")
    plan = expected()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        if len(set(names)) != len(names) or not names or sum(i.file_size for i in z.infolist()) > MAX_BUNDLE:
            raise ValueError("invalid bounded archive")
        found = [n.removesuffix(".grib.bin") for n in names if n.endswith(".grib.bin")]
        allowed = {stem + suffix for stem in found
                   for suffix in (".grib.bin", ".receipt.json", ".grib.sha256.bin")}
        if not found or set(names) != allowed or not set(found) <= plan.keys() or z.testzip() is not None:
            raise ValueError("unexpected archive inventory")
        records = []
        for stem in sorted(found):
            req = plan[stem]
            rec = z.read(stem + ".receipt.json")
            side = z.read(stem + ".grib.sha256.bin")
            data = z.read(stem + ".grib.bin")
            obj = json.loads(rec)
            digest = cds.digest(data)
            parts = side.decode("ascii").split()
            if (obj["dataset"] != cds.DATASET or cds.canonical(obj["request"]) != cds.canonical(req)
                    or obj["status"] != SOURCE_STATUS or obj["sha256"] != digest
                    or obj["bytes"] != len(data) or obj["grib_messages"] != cds.count(req)
                    or cds.grib_count(data) != cds.count(req)
                    or parts != [digest, stem + ".grib"]):
                raise ValueError("source receipt or original mismatch")
            records.append((stem, req, data, rec, side))
        return records


def summary(records):
    names = {r[0] for r in records}
    missing = sorted(set(expected()) - names)
    return {"schema": "cds-owner-reconciliation/1", "state": "COMPLETE_INVENTORY_VERIFIED" if not missing else "PARTIAL_INVENTORY_VERIFIED",
            "blocks": len(records), "fields": sum(cds.count(r[1]) for r in records),
            "missing_blocks": missing, "operational": False, "ledger_eligible": False,
            "remote_job_identity": "NOT_PROVIDED_BY_OWNER_RECEIPT", "cds_requests_performed": 0,
            "native_archive_imported": False, "semantic_qc": "PENDING"}


def locate_bundle(store):
    # Fallback only when the original is not visible; never bypass corruption.
    meta = store.stat(COMPLETE)
    if meta is not None:
        return COMPLETE, meta
    return HANDOFF, store.stat(HANDOFF)


def same_or_absent(store, path, raw):
    meta = store.stat(path)
    if meta is not None and (meta["size"] != len(raw) or meta["sha256"] != cds.digest(raw)
                             or store.get(path) != raw):
        raise ValueError("existing archived provenance differs")
    return meta is not None


def reconcile(store, records):
    from archive_store import check_quota
    report = summary(records)
    # No partial inventory promotion. Validate all conflicts before writing any file.
    if report["missing_blocks"]:
        raise ValueError("complete nine-block inventory required for import")
    work = []
    reserve = cds.RESERVE
    for stem, req, raw, rec, side in records:
        prior = cds.restore(store, req)
        if prior is not None and (prior["sha256"] != cds.digest(raw) or prior["bytes"] != len(raw)):
            raise ValueError("conflicting native original; preserve both sources")
        root = "copernicus/cds/owner-provenance/v1/" + cds.request_id(req) + "/" + cds.digest(rec)
        evidence = [(root + "/" + stem + ".receipt.json", rec),
                    (root + "/" + stem + ".grib.sha256", side)]
        for path, body in evidence:
            if not same_or_absent(store, path, body):
                reserve += len(body)
        if prior is None:
            reserve += len(raw) + len(cds.encode(cds.receipt(req, raw, None)))
        work.append((req, raw, evidence, prior))
    if check_quota(store.quota(), reserve) is not True:
        raise ValueError("archive quota unknown or insufficient")
    for req, raw, evidence, prior in work:
        for path, body in evidence:
            if not same_or_absent(store, path, body):
                store.put(path, body)
            if not same_or_absent(store, path, body):
                raise ValueError("provenance readback missing")
        # Null is intentional: local Mac receipts are not server job receipts.
        native = cds.preserve(store, req, raw, None) if prior is None else prior
        if cds.restore(store, req) != native:
            raise ValueError("native readback mismatch")
    report.update(state="OWNER_ORIGINALS_RECONCILED", native_archive_imported=True,
                  newly_imported=sum(prior is None for _, _, _, prior in work),
                  already_present=sum(prior is not None for _, _, _, prior in work))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--drive", action="store_true")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if bool(args.bundle) == args.drive or (args.execute and not args.drive):
        parser.error("choose local audit or authorized Drive readback")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    try:
        if args.drive:
            if (os.getenv("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
                    or os.getenv("GITHUB_REF") != "refs/heads/release/0.8.0-dev"
                    or os.getenv("GITHUB_EVENT_NAME") not in ("push", "workflow_dispatch")
                    or os.getenv("GDRIVE_FOLDER_ID") != ROOT):
                raise PermissionError("authorized private archive required")
            from archive_store import GDriveStore
            with tempfile.TemporaryDirectory() as state:
                store = GDriveStore(state_dir=state)
                name, meta = locate_bundle(store)
                if meta is None:
                    raise FileNotFoundError("complete input not published")
                if not 0 < meta["size"] <= MAX_BUNDLE:
                    raise ValueError("invalid input size")
                raw = store.get(name)
                if len(raw) != meta["size"] or cds.digest(raw) != meta["sha256"]:
                    raise ValueError("bundle readback mismatch")
                records = inspect_bundle(raw)
                report = reconcile(store, records) if args.execute else summary(records)
        else:
            if not 0 < args.bundle.stat().st_size <= MAX_BUNDLE:
                raise ValueError("invalid input size")
            report = summary(inspect_bundle(args.bundle.read_bytes()))
    except Exception as exc:
        report = {"state": "UNKNOWN", "error_type": type(exc).__name__, "operational": False,
                  "native_archive_imported": False, "cds_requests_performed": 0}
    args.out.write_bytes(cds.encode(report))
    print(report["state"])
    return int(report["state"] == "UNKNOWN")


if __name__ == "__main__":
    raise SystemExit(main())
