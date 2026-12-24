"""Acquire only the seven frozen same-day MYD10A1 CMR granules."""
import argparse
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone

ROWS = [
    ("2026-10-06", "G4348954954-NSIDC_CPRD", "MYD10A1.A2026279.h18v04.061.2026281032908.hdf", 7923404),
    ("2026-10-18", "G4379033085-NSIDC_CPRD", "MYD10A1.A2026291.h18v04.061.2026293032323.hdf", 7190150),
    ("2026-10-30", "G4396680235-NSIDC_CPRD", "MYD10A1.A2026303.h18v04.061.2026305083238.hdf", 8730240),
    ("2026-11-11", "G4409971945-NSIDC_CPRD", "MYD10A1.A2026315.h18v04.061.2026317032255.hdf", 6497994),
    ("2026-11-23", "G4428608919-NSIDC_CPRD", "MYD10A1.A2026327.h18v04.061.2026330020703.hdf", 7214728),
    ("2026-12-05", "G4445522120-NSIDC_CPRD", "MYD10A1.A2026339.h18v04.061.2026343002619.hdf", 8435335),
    ("2026-12-17", "G4464357787-NSIDC_CPRD", "MYD10A1.A2026351.h18v04.061.2026353022457.hdf", 4392585),
]
BASE = "https://data.nsidc.earthdatacloud.nasa.gov/nsidc-cumulus-prod-protected/MODIS/MYD10A1/61/"
RECEIPT_SHA = "6cde878ce5ee61ebf6996399dc2893067f4d05ce7789e491b78ac80bae9783cb"


def verify(path, size):
    if path.stat().st_size != size:
        raise ValueError(f"CMR size mismatch: {path.name}")
    with path.open("rb") as f:
        if f.read(4) != bytes.fromhex("0e031301"):
            raise ValueError(f"Not HDF4: {path.name}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--execute", action="store_true")
    a = p.parse_args()
    plan = [{"date": d, "concept_id": g, "file": n, "expected_bytes": s,
             "url": BASE + d.replace("-", "/") + "/" + n}
            for d, g, n, s in ROWS]
    if not a.execute:
        print(json.dumps(plan, indent=2))
        return
    a.out.mkdir(parents=True, exist_ok=True)
    receipt = a.out / "acquisition_receipt.json"
    if receipt.exists():
        raise FileExistsError("Original receipt preserved; use a new directory")
    for x in plan:
        f = a.out / x["file"]
        if f.exists():
            verify(f, x["expected_bytes"])
    pending = [x["url"] for x in plan if not (a.out / x["file"]).exists()]
    if pending:
        import earthaccess
        auth = earthaccess.login(strategy="interactive", persist=False)
        if not auth.authenticated:
            raise RuntimeError("Earthdata authentication failed")
        earthaccess.download(pending, local_path=str(a.out), threads=2)
    for x in plan:
        f = a.out / x["file"]
        x["sha256"] = verify(f, x["expected_bytes"])
        x["hdf4_signature_verified"] = True
        print("HDF4_SIZE_SHA256_OK", f.name, flush=True)
    receipt.write_text(json.dumps({
        "schema": "alp-sar-myd10a1-acquisition-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "catalog_receipt_sha256": RECEIPT_SHA, "files": plan,
        "provider_checksum_verified": False, "hdf_decoded": False,
        "snow_state_verified": False, "operational": False, "ledger_eligible": False
    }, indent=2, allow_nan=False))
    files = [(x["sha256"], x["file"]) for x in plan]
    files.append((hashlib.sha256(receipt.read_bytes()).hexdigest(), receipt.name))
    (a.out / "SHA256SUMS").write_text("".join(f"{h}  {n}\n" for h, n in files))
    print("ALP_MYD10A1_ACQUISITION_COMPLETE")


if __name__ == "__main__":
    main()
