"""Acquire exact-date Terra and VIIRS alternatives after Aqua QA abstention."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROWS = [
("2026-10-06","MOD10A1","G4348952736-NSIDC_CPRD","MOD10A1.A2026279.h18v04.061.2026281032907.hdf",7423695),
("2026-10-18","MOD10A1","G4379043767-NSIDC_CPRD","MOD10A1.A2026291.h18v04.061.2026293033256.hdf",7669453),
("2026-10-30","MOD10A1","G4396495426-NSIDC_CPRD","MOD10A1.A2026303.h18v04.061.2026305030329.hdf",7923337),
("2026-11-11","MOD10A1","G4409976545-NSIDC_CPRD","MOD10A1.A2026315.h18v04.061.2026317033924.hdf",6178440),
("2026-11-23","MOD10A1","G4426499986-NSIDC_CPRD","MOD10A1.A2026327.h18v04.061.2026329025759.hdf",7565363),
("2026-10-06","VNP10A1","G4346933676-NSIDC_CPRD","VNP10A1.A2026279.h18v04.002.2026280092722.h5",9809531),
("2026-10-18","VNP10A1","G4381820505-NSIDC_CPRD","VNP10A1.A2026291.h18v04.002.2026294184630.h5",9161988),
("2026-10-30","VNP10A1","G4398311254-NSIDC_CPRD","VNP10A1.A2026303.h18v04.002.2026306233918.h5",10094680),
]
BASE = "https://data.nsidc.earthdatacloud.nasa.gov/nsidc-cumulus-prod-protected/"
CATALOG_RECEIPT_SHA256 = "6cde878ce5ee61ebf6996399dc2893067f4d05ce7789e491b78ac80bae9783cb"

def plan():
    rows = []
    for day, product, cid, name, size in ROWS:
        path = "MODIS/MOD10A1/61/" if product == "MOD10A1" else "VIIRS/VNP10A1/2/"
        rows.append(dict(date=day, product=product, concept_id=cid, file=name,
                         expected_bytes=size, url=BASE+path+day.replace("-","/")+"/"+name))
    return rows

def verify(path, row):
    if path.stat().st_size != row["expected_bytes"]:
        raise ValueError(f"size mismatch: {path.name}")
    with path.open("rb") as f:
        signature = f.read(8)
    expected = bytes.fromhex("0e031301") if row["product"] == "MOD10A1" else b"\x89HDF\r\n\x1a\n"
    if not signature.startswith(expected):
        raise ValueError(f"wrong HDF signature: {path.name}")
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    rows = plan()
    if not args.execute:
        print(json.dumps(rows, indent=2))
        return
    args.out.mkdir(parents=True, exist_ok=True)
    receipt = args.out / "acquisition_receipt.json"
    manifest = args.out / "SHA256SUMS"
    if receipt.exists() or manifest.exists():
        raise FileExistsError("Original receipt preserved")
    for row in rows:
        path = args.out / row["file"]
        if path.exists():
            verify(path,row)
    urls = [row["url"] for row in rows if not (args.out / row["file"]).exists()]
    if urls:
        import earthaccess
        auth = earthaccess.login(strategy="interactive", persist=False)
        if not auth.authenticated:
            raise RuntimeError("Earthdata authentication failed")
        earthaccess.download(urls, local_path=str(args.out), threads=2)
    for row in rows:
        row["sha256"] = verify(args.out / row["file"],row)
        row["signature_verified"] = True
        print("SIZE_SHA256_SIGNATURE_OK",row["file"],flush=True)
    receipt.write_text(json.dumps(dict(schema="alp-sar-optical-alternatives-v1",
        created_utc=datetime.now(timezone.utc).isoformat(),
        catalog_receipt_sha256=CATALOG_RECEIPT_SHA256,files=rows,
        provider_checksum_verified=False,decoded=False,snow_state_verified=False,
        operational=False,ledger_eligible=False),indent=2,allow_nan=False))
    manifest.write_text("".join(f"{r['sha256']}  {r['file']}\n" for r in rows)+
                        hashlib.sha256(receipt.read_bytes()).hexdigest()+"  "+receipt.name+"\n")
    print("ALP_OPTICAL_ALTERNATIVES_COMPLETE")

if __name__ == "__main__":
    main()
