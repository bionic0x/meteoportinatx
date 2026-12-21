"""One-time owner-authorized handoff to the SAME MeteoPortinatx OAuth application.

Requires existing local GDRIVE_* environment. No CDS requests, no new scopes,
no GitHub secrets access, no changes to ACLs, no overwrite.
"""
import argparse
import os
from pathlib import Path
import tempfile

import cds_owner_import as owner
import copernicus_native as cds


def validate(raw):
    records=owner.inspect_bundle(raw)
    report=owner.summary(records)
    if report["blocks"]!=9 or report["fields"]!=71760 or report["missing_blocks"]:
        raise ValueError("complete inventory required")
    return report


def publish(store,raw):
    from archive_store import check_quota
    report=validate(raw)
    path, meta=owner.locate_bundle(store)
    if meta is not None:
        if not owner.same_or_absent(store,path,raw):
            raise ValueError("existing archive changed")
        state="EXISTING_VISIBLE_VERIFIED"
    else:
        if check_quota(store.quota(),cds.RESERVE+len(raw)) is not True:
            raise ValueError("archive quota unknown or insufficient")
        store.put(owner.HANDOFF,raw)
        if not owner.same_or_absent(store,owner.HANDOFF,raw):
            raise ValueError("handoff readback missing")
        state="HANDOFF_CREATED_READBACK_VERIFIED"
    return {**report,"state":state,"native_archive_imported":False,
            "handoff_sha256":cds.digest(raw),"handoff_bytes":len(raw)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--execute",action="store_true")
    args=parser.parse_args()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    try:
        if not 0<args.bundle.stat().st_size<=owner.MAX_BUNDLE:
            raise ValueError("bundle size")
        raw=args.bundle.read_bytes()
        report=validate(raw)
        if args.execute:
            if os.environ.get("GDRIVE_FOLDER_ID")!=owner.ROOT or os.environ.get("GITHUB_ACTIONS")=="true":
                raise PermissionError("local authorized archive only")
            from archive_store import GDriveStore
            with tempfile.TemporaryDirectory() as state:
                report=publish(GDriveStore(state_dir=state),raw)
    except Exception as exc:
        report={"state":"UNKNOWN","error_type":type(exc).__name__,"operational":False,
                "cds_requests_performed":0}
    args.out.write_bytes(cds.encode(report))
    print(report["state"])
    return int(report["state"]=="UNKNOWN")


if __name__=="__main__":
    raise SystemExit(main())
