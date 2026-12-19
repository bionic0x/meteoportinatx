"""Replay the immutable 18 Dec RC4 pilot; no recapture and no pressure promotion."""
import argparse
import json
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

from alp_rc4 import canonical, clock, digest, match, metrics, utc

ARTIFACT_SHA = "b486c4655793fa3345d1ad1c80391354136431c42372a5770d2c4bf962b494f3"
RECEIPT_SHA = "1edd23c93031cfbb4b3cab6fd1ee8cd8edc34ae2ee6fb7fe7c682a569fb09955"
PUBLISHED = utc("2026-12-18T10:08:24.655688Z")


def restore_forecast(archive, dest, expected=ARTIFACT_SHA):
    if digest(archive.read_bytes()) != expected:
        raise ValueError("pilot ZIP hash mismatch")
    with ZipFile(archive) as source:
        names = set()
        for item in source.infolist():
            p = PurePosixPath(item.filename)
            if not p.parts or p.parts[0] != "forecast" or item.is_dir():
                continue
            if len(p.parts) != 2 or p.suffix != ".json" or p.name in names:
                raise ValueError("invalid or duplicate forecast archive path")
            names.add(p.name)
            (dest / p.name).write_bytes(source.read(item))
        if "receipt.json" not in names:
            raise ValueError("missing frozen receipt")


def report(snapshot):
    # Pressure reference is not independently established for XEMA.
    rows = snapshot["pairs"]
    temperature = [r for r in rows if r["variable"] == "temperature_c"]
    return {**snapshot, "pairs": temperature, "metrics": metrics({**snapshot, "pairs": temperature}),
            "pressure_reference_status": "UNVERIFIED",
            "withheld_wet_bulb_candidate_pairs": sum(r["variable"] == "wet_bulb_c" for r in rows),
            "pilot_artifact_id": 17215728729, "pilot_artifact_sha256": ARTIFACT_SHA,
            "campaign_started": False, "skill_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("zip", "measurements", "metadata", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        restore_forecast(args.zip, folder)
        snapshot = match(folder, args.measurements.read_bytes(), args.metadata.read_bytes(),
                         clock(), PUBLISHED, RECEIPT_SHA)
    result = report(snapshot)
    args.out.write_bytes(canonical(result))
    print(json.dumps({"metrics": result["metrics"], "qc_counts": result["qc_counts"],
                      "withheld_wet_bulb_candidate_pairs": result["withheld_wet_bulb_candidate_pairs"],
                      "skill_verified": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
