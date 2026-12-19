"""Offline bridge from the private station capture to RC4 thermal baselines.

Never acquires forecasts, publishes pairs, or certifies workflow timestamps.
"""
import hashlib
import json
from datetime import timedelta

from alp_rc4 import STATIONS, MODELS as RC4_MODELS, derive, utc
from alp_xema_station_profile import MODELS, GFS, cycle, archive_eligible_counts, archive_baseline_counts, summarize, finite

ALLOWED_MODELS = set(MODELS) | set(RC4_MODELS) | {GFS}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def adapt(manifest_raw, seal_raw, raw_files, expected_manifest_sha, expected_seal_sha):
    if digest(manifest_raw) != expected_manifest_sha or digest(seal_raw) != expected_seal_sha:
        raise ValueError("private receipt hash mismatch")
    manifest, seal = json.loads(manifest_raw), json.loads(seal_raw)
    if (manifest["schema"] != "alp-xema-station-profile-pilot/1"
            or seal["schema"] != "alp-xema-station-profile-readback/1"
            or seal["manifest_sha256"] != expected_manifest_sha
            or seal["manifest_path"] != "alp/runs/xema-station-profile/"+expected_manifest_sha+".json"
            or seal["readback_verified"] is not True):
        raise ValueError("private lineage mismatch")
    if manifest["raw_sha256"] != {k:digest(v) for k,v in sorted(raw_files.items())}:
        raise ValueError("raw object inventory mismatch")
    frozen = utc(seal["manifest_readback_at_utc"])
    completed = utc(manifest["completed_at_utc"])
    if frozen < completed or seal["future_candidates_after_readback"] != archive_eligible_counts(manifest,frozen):
        raise ValueError("readback chronology/count mismatch")
    modern = "baseline_future_candidates_after_readback" in seal
    baseline_counts = archive_baseline_counts(manifest, frozen) if modern else None
    if modern and seal["baseline_future_candidates_after_readback"] != baseline_counts:
        raise ValueError("baseline readback count mismatch")
    planned = None
    if "request_plan" in manifest:
        from alp_rc4_request_plan import plan
        received=manifest["request_plan"]
        if received != plan(received["scope"],budget=received["max_attempts"]):
            raise ValueError("request plan identity mismatch")
        planned={(r["model"],r["station_id"]):r for r in received["requests"] if r["kind"]=="profile"}
        if set(manifest["models"]) != {r["model"] for r in received["requests"]}:
            raise ValueError("capture model scope mismatch")
    rows, skipped = [], []
    for model, info in manifest["models"].items():
        if model not in ALLOWED_MODELS:
            raise ValueError("unexpected model")
        if info["state"] != "CAPTURED_UNATTESTED":
            skipped.append({"model":model,"reason":info["state"]})
            continue
        run = utc(info["cycle_requested_utc"])
        if (utc(info["cycle_after_utc"]) != run
                or cycle(raw_files[model+"-before.json"],completed) != run
                or cycle(raw_files[model+"-after.json"],completed) != run):
            raise ValueError("cycle metadata mismatch")
        for sid, station in info["stations"].items():
            if sid not in STATIONS:
                raise ValueError("unexpected station")
            if station["state"] != "CAPTURED_UNATTESTED":
                skipped.append({"model":model,"station":sid,"reason":station["state"]})
                continue
            if station["requested_location"] != STATIONS[sid] or station["requested_station"] != sid:
                raise ValueError("station identity mismatch")
            if planned is not None and ((model,sid) not in planned or
                    station.get("evaluation_height_m") != planned[model,sid]["evaluation_height_m"]):
                raise ValueError("station outside request plan or height mismatch")
            raw = raw_files[model+"-"+sid+".json"]
            if digest(raw) != station["source_sha256"]:
                raise ValueError("station source mismatch")
            acquired = utc(station["acquired_utc"])
            if not run <= acquired <= completed <= frozen or acquired-run > timedelta(hours=36):
                raise ValueError("capture chronology mismatch")
            if modern:
                # Recompute from the original bytes, not the derived manifest values.
                summary = summarize(raw, model, sid, run, acquired,
                                    evaluation_height_m=station["evaluation_height_m"])
                for key in ("requested_location", "requested_station", "returned_grid",
                            "source_sha256", "evaluation_height_m", "samples",
                            "known_temperature_samples", "experimental_hourly_mean_candidates",
                            "experimental_baseline_hourly_mean_candidates", "baseline_policy",
                            "vertical_qc_counts", "surface_temperature_qc_counts"):
                    if summary[key] != station[key]:
                        raise ValueError("baseline source replay mismatch: " + key)
                candidates = {}
                methods = {**summary["experimental_baseline_hourly_mean_candidates"],
                           "vertical": summary["experimental_hourly_mean_candidates"]}
                for method, windows in methods.items():
                    for window in windows:
                        start, end = utc(window["valid_from_utc"]), utc(window["valid_to_utc"])
                        value = window["temperature_mean_estimate_c"]
                        if start <= frozen or not finite(value):
                            continue
                        if end-start != timedelta(hours=1):
                            raise ValueError("invalid candidate interval")
                        key = (start.isoformat(), end.isoformat())
                        candidates.setdefault(key, {})[method] = value
                counts = baseline_counts[model][sid]
                if (sum("raw" in v for v in candidates.values()) != counts["raw"]
                        or sum("fixed" in v for v in candidates.values()) != counts["fixed"]
                        or sum({"raw", "fixed"} <= set(v) for v in candidates.values()) != counts["common_raw_fixed"]
                        or sum("vertical" in v for v in candidates.values()) !=
                           seal["future_candidates_after_readback"][model][sid]["known_future_after_readback"]):
                    raise ValueError("replayed support differs")
                for (start, end), variants in sorted(candidates.items()):
                    rows.append({"variable":"temperature_c","valid_from":start,"valid_to":end,
                                 "variants":variants,"model":model,"station":sid,"cycle_utc":run.isoformat(),
                                 "source_sha256":digest(raw),"manifest_sha256":expected_manifest_sha,
                                 "readback_receipt_sha256":expected_seal_sha,
                                 "target_height_basis":"sealed nominal evaluation height; instrument height not verified",
                                 "evaluation_height_m":summary["evaluation_height_m"],
                                 "vertical_qc_counts":summary["vertical_qc_counts"],
                                 "surface_temperature_qc_counts":summary["surface_temperature_qc_counts"]})
                continue
            derived = derive(json.loads(raw), STATIONS[sid], model, run, acquired)
            returned = station["returned_grid"]
            if derived["returned_location"] != [returned["latitude"],returned["longitude"],returned["elevation_m"]]:
                raise ValueError("returned grid identity mismatch")
            for rec in derived["records"]:
                if rec["variable"] != "temperature_c" or utc(rec["valid_from"]) <= frozen:
                    continue
                rows.append({**rec,"model":model,"station":sid,"cycle_utc":run.isoformat(),
                             "source_sha256":digest(raw),"manifest_sha256":expected_manifest_sha,
                             "readback_receipt_sha256":expected_seal_sha,
                             "target_height_basis":"nominal station ground plus 2 m; instrument height not verified"})
    return {"schema":"alp-rc4-private-profile-adapter/1","temperature_candidates":rows,
            "skipped":skipped,"baseline_future_candidates_after_readback":baseline_counts,
            "manifest_sha256":expected_manifest_sha,"readback_receipt_sha256":expected_seal_sha,
            "independent_prospective_time_verified":False,"observation_matching_state":"NOT_EXECUTED",
            "pressure_reference_verified":False,"skill_verified":False,"operational_release_ready":False,
            "scope":"offline candidate derivation only; externally verify workflow completion, instrument metadata and QC before pairing"}
