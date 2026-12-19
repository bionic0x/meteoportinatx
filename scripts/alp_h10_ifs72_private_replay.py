"""Reproduce the conditional IFS72 coupled replay using private original archives."""
import argparse
import json
from pathlib import Path
import tempfile
import zipfile

from archive_store import GDriveStore
from alp_radiation_preserve import ARTIFACTS, restore_zip
from alp_ifs72_atmospheric_endpoints import decode, endpoint, LEADS, PARAMS
from alp_ifs72_frozen_recovery import run as reconstruct
from alp_h10_ifs72_coupled_replay import verify_atmosphere_zip, build, digest
from alp_h10_ifs72_wet_replay import build as build_wet

PINS = {
    "coverage": 17311866460,
    "original": 17306374615,
    "selective": 17312282626,
    "atmosphere": 17313614425,
}
ATMOSPHERE_SHA = "a44d6fcf2d1cc75d014d0d7ffe79b78ae4cdc4f8fb3f2c8e21934a4f0cf686f3"


def fresh_decode(archive, raw, *, decoder=decode):
    receipt = json.loads(raw)
    if set(receipt["leads"]) != {str(k) for k in LEADS}:
        raise ValueError("incomplete atmospheric lead inventory")
    count = 0
    with zipfile.ZipFile(archive) as z:
        for lead in LEADS:
            e = receipt["leads"][str(lead)]
            fields = e["fields"]
            if set(fields) != set(PARAMS):
                raise ValueError("incomplete atmospheric field inventory")
            decoded_fields = {}
            for param, item in fields.items():
                if item["status"] != "DECODED":
                    raise ValueError("missing atmospheric field")
                row = decoder(z.read(f"step{lead}-{param}.grib2"), param, lead)
                if row != item["decoded"]:
                    raise ValueError("fresh atmospheric decode differs")
                decoded_fields[param] = {"status": "DECODED", "decoded": row}
                count += 1
            if endpoint(decoded_fields) != e["endpoint"]:
                raise ValueError("fresh endpoint differs")
    if count != 125:
        raise ValueError("incomplete fresh decode")
    return count


def build_replays(radiation, atmosphere, restores, count):
    if count != 125 or len(restores) != 4 or any(
            r.get("readback_verified") is not True for r in restores):
        raise ValueError("private archive verification incomplete")
    rad_sha = digest(radiation)
    dry = build(radiation, atmosphere, rad_sha=rad_sha, atm_sha=digest(atmosphere))
    wet = build_wet(radiation, atmosphere, rad_sha=rad_sha)
    provenance = dict(restored_archives=restores, fresh_atmosphere_fields=count,
                      fresh_radiation_fields=48, atmosphere_raw_members_verified=True,
                      receipt_authentication="pinned private archives restored and decoded with ecCodes")
    dry.update(provenance)
    wet.update(provenance)
    return dry, wet


def run(store, out):
    if ARTIFACTS[PINS["atmosphere"]] != (50496607198, 66104329, ATMOSPHERE_SHA):
        raise ValueError("unexpected atmospheric archive pin")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        paths = {k: root / (k + ".zip") for k in PINS}
        restores = [restore_zip(store, aid, paths[k]) for k, aid in PINS.items()]
        for receipt in restores:
            print(json.dumps(receipt))
        raw = verify_atmosphere_zip(paths["atmosphere"], ATMOSPHERE_SHA)
        count = fresh_decode(paths["atmosphere"], raw)
        rad = root / "radiation.json"
        reconstruct(paths["coverage"], paths["original"], rad, paths["selective"])
        radiation = rad.read_bytes()
        result, wet = build_replays(radiation, raw, restores, count)
    out.mkdir(parents=True, exist_ok=True)
    (out / "coupled-replay.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    (out / "wet-replay.json").write_text(json.dumps(wet, indent=2, allow_nan=False) + "\n")
    wet_trials = [t for s in wet["scenarios"] for t in s["runs"]]
    print(json.dumps({"wet_trials": len(wet_trials), "wet_complete_trials": sum(t["complete"] for t in wet_trials),
                      "max_wet_mass_residual": max(abs(t["mass_residual_kg_m2"]) for t in wet_trials),
                      "max_wet_energy_residual": max(abs(t["energy_residual_j_m2"]) for t in wet_trials)}))
    print(json.dumps({"fresh_atmosphere_fields": count,
                      "fresh_radiation_fields": 48,
                      "scenarios": {k: [{"elapsed_seconds": t["elapsed_seconds"],
                                        "termination": t["termination"],
                                        "mass_residual": t["mass_residual_kg_m2"],
                                        "energy_residual": t["energy_residual_j_m2"]}
                                       for t in s["trials"]]
                                    for k, s in result["scenarios"].items()}}))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    run(GDriveStore(), p.parse_args().out)
