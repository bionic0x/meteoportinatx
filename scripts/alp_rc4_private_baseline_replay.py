"""Replay the archived RC4 temperature baseline contract, never acquire or score NWP."""
from datetime import datetime, timedelta
import json
import os

import alp_xema_station_profile as pilot
from archive_store import GDriveStore
from alp_operate import put, quota_gate

MANIFEST = "f8fd91f5311048abdd3d4ad757005c9ee34f03f669c749ee367790c00aa8edc1"
SEAL = "7430befee5cc4e8fb931e390901021380e695f5566d19d5a8b2676f1689351c5"
PREFIX = "alp/runs/xema-station-profile/"


def checked(store, path, digest):
    raw = store.get(path)
    if pilot.digest(raw) != digest:
        raise ValueError("private source digest differs")
    return raw


def replay(store, manifest_sha=MANIFEST, seal_sha=SEAL):
    manifest = json.loads(checked(store, PREFIX + manifest_sha + ".json", manifest_sha))
    seal = json.loads(checked(store, PREFIX + "readback/" + seal_sha + ".json", seal_sha))
    if (manifest["schema"] != "alp-xema-station-profile-pilot/1"
            or seal["schema"] != "alp-xema-station-profile-readback/1"
            or seal["manifest_sha256"] != manifest_sha
            or seal["manifest_path"] != PREFIX + manifest_sha + ".json"
            or seal["readback_verified"] is not True):
        raise ValueError("original readback lineage differs")
    cutoff = datetime.fromisoformat(seal["manifest_readback_at_utc"])
    if pilot.archive_eligible_counts(manifest, cutoff) != seal["future_candidates_after_readback"]:
        raise ValueError("original vertical eligibility differs")
    raw = {name: checked(store, "alp/objects/" + h[:2] + "/" + h, h)
           for name, h in manifest["raw_sha256"].items()}
    rebuilt = {"completed_at_utc": manifest["completed_at_utc"], "models": {}}
    records = []
    for model, info in manifest["models"].items():
        copy = {**info, "stations": {}}
        rebuilt["models"][model] = copy
        for station, row in info.get("stations", {}).items():
            if row["state"] != "CAPTURED_UNATTESTED" or info["state"] != "CAPTURED_UNATTESTED":
                copy["stations"][station] = {"state": "UNKNOWN"}
                continue
            run = datetime.fromisoformat(info["cycle_requested_utc"])
            acquired = datetime.fromisoformat(row["acquired_utc"])
            if (info["cycle_requested_utc"] != info.get("cycle_after_utc")
                    or pilot.cycle(raw[model+"-before.json"], acquired) != run
                    or pilot.cycle(raw[model+"-after.json"], datetime.fromisoformat(manifest["completed_at_utc"])) != run):
                raise ValueError("original cycle changed")
            source = raw[model+"-"+station+".json"]
            if pilot.digest(source) != row["source_sha256"]:
                raise ValueError("profile identity differs")
            new = pilot.summarize(source, model, station, run, acquired,
                                  evaluation_height_m=row["evaluation_height_m"])
            for key in ("returned_grid", "requested_location", "source_sha256",
                        "known_temperature_samples", "experimental_hourly_mean_candidates"):
                if new[key] != row[key]:
                    raise ValueError("original vertical replay differs: " + key)
            copy["stations"][station] = {"state": row["state"], **new}
            variants = new["experimental_baseline_hourly_mean_candidates"]
            fixed = {(x["valid_from_utc"], x["valid_to_utc"]): x for x in variants["fixed"]}
            for x in variants["raw"]:
                y = fixed.get((x["valid_from_utc"], x["valid_to_utc"]))
                start, end = (datetime.fromisoformat(x[k]) for k in ("valid_from_utc", "valid_to_utc"))
                if (y is None or start <= cutoff or start <= acquired or end-start != timedelta(hours=1)
                        or not pilot.finite(x["temperature_mean_estimate_c"])
                        or not pilot.finite(y["temperature_mean_estimate_c"])):
                    continue
                records.append({"model": model, "station_id": station, "cycle_requested_utc": run.isoformat(),
                                "source_sha256": row["source_sha256"], "valid_from_utc": start.isoformat(),
                                "valid_to_utc": end.isoformat(), "matures_no_earlier_than_utc": x["matures_no_earlier_than_utc"],
                                "raw_c": x["temperature_mean_estimate_c"], "fixed_c": y["temperature_mean_estimate_c"],
                                "observed_c": None, "score_eligible": False})
    counts = pilot.archive_baseline_counts(rebuilt, cutoff)
    if len(records) != sum(s["common_raw_fixed"] for m in counts.values() for s in m.values()):
        raise ValueError("baseline support mismatch")
    return {"schema": "alp-rc4-retrospective-baseline-replay/1",
            "manifest_sha256": manifest_sha, "readback_receipt_sha256": seal_sha,
            "original_readback_at_utc": cutoff.isoformat(),
            "original_run_id": seal["workflow_run_id"], "named_objects_verified": len(raw),
            "unique_objects_verified": len(set(manifest["raw_sha256"].values())),
            "counts": counts, "records": records, "observation_matching_executed": False,
            "independent_prospective_time_verified": False, "scientific_skill_verified": False,
            "operational": False}


def main():
    if (os.environ.get("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") not in ("push", "workflow_dispatch")):
        raise PermissionError("trusted main only")
    store = GDriveStore()
    result = replay(store)
    if (len(result["records"]), result["named_objects_verified"], result["unique_objects_verified"]) != (92, 8, 6):
        raise ValueError("frozen campaign support differs")
    quota_gate(store)
    payload = (json.dumps(result, sort_keys=True, allow_nan=False)+"\n").encode()
    h = put(store, payload)
    path = "alp/runs/xema-station-profile/baseline-replay/" + h + ".json"
    store.put(path, payload)
    if store.get(path) != payload:
        raise RuntimeError("private derived replay readback differs")
    print(json.dumps({k:v for k,v in result.items() if k != "records"} | {
        "record_count":len(result["records"]), "result_sha256":h, "result_path":path, "readback_verified":True}))


if __name__ == "__main__":
    main()
