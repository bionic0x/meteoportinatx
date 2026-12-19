"""H10.6 paired SWE manifest transport and graph integrity, research only."""
from datetime import timedelta
import json

from alp_validation import canonical, sha, stamp
from alp_snowpack_validation import digest_ok, finite, forecast, restore_object
from alp_snowpack_observations import build as initialize

PREFIX = "alp/runs/h10-paired-swe"
LEADS = (24, 48, 72)
LINKS = ("config_sha256", "evidence_sha256", "forcing_sha256", "observations_sha256")
FLAGS = ("independent_prospective_time_verified", "prospective_scoring_ready",
         "operational_release_ready")


def _digest(d):
    if not digest_ok(d):
        raise ValueError("invalid digest")
    return d


def _object_path(d):
    return f"{PREFIX}/objects/{_digest(d)[:2]}/{d}"


def _manifest_path(d):
    return f"{PREFIX}/manifests/{_digest(d)}.json"


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _json(raw, canonical_required=False):
    obj = json.loads(raw, object_pairs_hook=_pairs)
    if not isinstance(obj, dict):
        raise ValueError("object envelope required")
    if canonical_required and canonical(obj) != raw:
        raise ValueError("noncanonical archive object")
    return obj


def _check_flags(obj, keys):
    if any(obj.get(k) is not False for k in keys):
        raise ValueError("unexpected readiness or authentication claim")


def _graph(read_manifest, read_object, manifest_digest):
    """Return exact bytes only after checking all dependencies and bindings.

    Caller provides the trusted storage reader; this is not source or runtime
    attestation and never authenticates the time of forecast availability.
    """
    raw = read_manifest(_digest(manifest_digest))
    if sha(raw) != manifest_digest:
        raise ValueError("manifest hash mismatch")
    manifest = _json(raw, True)
    required = {"schema", "receipt_sha256", "captured_at", "support", *LINKS, *FLAGS}
    if set(manifest) != required or manifest["schema"] != "alp-paired-swe-freeze/1":
        raise ValueError("invalid manifest schema")
    _check_flags(manifest, FLAGS)
    receipts = manifest["receipt_sha256"]
    if (not isinstance(receipts, list) or len(receipts) != 6
            or not all(digest_ok(d) for d in receipts) or len(set(receipts)) != 6):
        raise ValueError("exactly six unique receipts required")
    cache = {}

    def load(digest):
        _digest(digest)
        if digest not in cache:
            obj = read_object(digest)
            if sha(obj) != digest:
                raise ValueError("dependency hash mismatch")
            cache[digest] = obj
        return cache[digest]

    config, result, forcing, observations = (
        _json(load(manifest[k]), k in ("config_sha256", "evidence_sha256"))
        for k in LINKS)
    policy_sources = config.get("source_file_sha256")
    if (config.get("schema") != "alp-paired-swe-policy/1" or config.get("leads_h") != list(LEADS)
            or not isinstance(policy_sources, dict) or not policy_sources
            or not all(isinstance(k, str) and k and digest_ok(v) for k, v in policy_sources.items())):
        raise ValueError("invalid configuration lineage")
    if (result.get("schema") != "alp-paired-swe-candidates/1" or result.get("target") != "swe"
            or result.get("unit") != "mm" or "depth" not in result or result["depth"] is not None
            or forcing.get("schema") != "alp-paired-swe-forcing/1" or forcing.get("basis") != "conditional"
            or observations.get("schema") != "alp-snow-observations/1"):
        raise ValueError("invalid paired input or result schema")
    _check_flags(result, ("independent_prospective_time_verified", "source_authenticated",
                          "spatial_support_verified", "scientific_skill_verified",
                          "operational_release_ready"))
    if any(result.get(k) != manifest[k] for k in ("forcing_sha256", "observations_sha256")):
        raise ValueError("result input hash mismatch")
    support = manifest["support"]
    if (not isinstance(support, dict)
            or set(support) != {"sample_id", "footprint_id", "lat", "lon", "elevation_m"}
            or any(not isinstance(support[k], str) or not support[k].strip()
                   for k in ("sample_id", "footprint_id"))
            or not all(finite(support[k]) for k in ("lat", "lon", "elevation_m"))
            or not -90 <= support["lat"] <= 90 or not -180 <= support["lon"] <= 180):
        raise ValueError("invalid support")
    if support != result.get("support") or support != forcing.get("support"):
        raise ValueError("sample support mismatch")
    for key in ("domain", "event_id", "issued_at", "cycle_at", "acquired_at", "provider", "model"):
        if (not isinstance(result.get(key), str) or not result[key].strip()
                or result[key] != forcing.get(key)):
            raise ValueError("input/result identity mismatch")
    issue, acquired, captured = (stamp(x) for x in
                                (result["issued_at"], result["acquired_at"], manifest["captured_at"]))
    if not stamp(result["cycle_at"]) <= issue <= acquired <= captured < issue + timedelta(hours=1):
        raise ValueError("invalid declared capture chronology")
    hours = forcing.get("hours")
    if (not isinstance(hours, list) or len(hours) != 72
            or any(stamp(row["valid_at"]) != issue + timedelta(hours=i)
                   for i, row in enumerate(hours, 1))):
        raise ValueError("invalid declared hourly axis")

    init = initialize(load(manifest["observations_sha256"]), forcing["piste_id"], result["issued_at"])
    obs = init.get("observation")
    if (init["state"] is None or obs is None or obs.get("support") != support
            or stamp(obs["observed_at"]) != issue or obs.get("observation_id") != result.get("initial_observation_id")
            or obs.get("bulk_temperature_kind") != "instrumental"
            or not finite(obs.get("bulk_temperature_c")) or not -50 <= obs["bulk_temperature_c"] <= 0
            or obs["bulk_temperature_c"] != result.get("initial_bulk_temperature_c")
            or init["state"][0] <= 0 or init["state"][1] != 0
            or sum(init["state"][:2]) != result.get("initial_swe_mm")):
        raise ValueError("initial observation binding mismatch")

    snapshots = result.get("snapshots")
    if not isinstance(snapshots, list) or len(snapshots) != 3:
        raise ValueError("three result horizons required")
    expected = []
    for lead, row in zip(LEADS, snapshots):
        if (type(row.get("lead_h")) is not int or row["lead_h"] != lead
                or stamp(row["valid_at"]) != issue + timedelta(hours=lead)
                or row["valid_at"] != hours[lead - 1]["valid_at"]
                or any(not finite(row.get(k)) or row[k] < 0 for k in ("H9", "H10"))
                or any(not finite(row.get(k)) or abs(row[k]) > tol for k, tol in
                       (("mass_residual_h9", 1e-7), ("mass_residual_h10", 1e-7),
                        ("energy_residual_h10", 1e-4)))):
            raise ValueError("invalid candidate horizon or declared conservation")
        for model in ("H9", "H10"):
            record = {"domain": result["domain"], "sample_id": support["sample_id"],
                      "event_id": result["event_id"], "target": "swe", "unit": "mm",
                      "valid_at": row["valid_at"], "issued_at": result["issued_at"],
                      "captured_at": manifest["captured_at"], "model": model, "value": row[model],
                      "evidence_sha256": manifest["evidence_sha256"],
                      "config_sha256": manifest["config_sha256"]}
            _, _, prospective = forecast(record)
            if not prospective:
                raise ValueError("invalid declared forecast chronology")
            expected.append(canonical({"schema": "alp-snow-validation-receipt/1",
                                       "kind": "forecast", "record": record}))
    for digest, expected_raw in zip(receipts, expected):
        if load(digest) != expected_raw:
            raise ValueError("receipt does not bind to paired result")
    return raw, cache


def _report(digest, count, backend, readback):
    return {"schema": "alp-paired-swe-store-audit/1", "manifest_sha256": digest,
            "backend": backend, "dependency_objects": count, "receipts": 6,
            "graph_integrity_verified": True, "backend_readback_verified": readback,
            "independent_prospective_time_verified": False, "source_authenticated": False,
            "runtime_recomputed": False, "spatial_support_verified": False,
            "prospective_scoring_ready": False, "scientific_skill_verified": False,
            "operational_release_ready": False}


def preserve_batch(root, store, digest):
    """Validate local graph before any write, publish manifest last.

    Uses existing immutable put/get contract. Readback is byte comparison,
    not independently witnessed time. No weather or observation acquisition.
    """
    def read(d):
        return restore_object(root, d)
    manifest, dependencies = _graph(read, read, digest)
    for key, raw in dependencies.items():
        path = _object_path(key)
        store.put(path, raw)
        if store.get(path) != raw:
            raise ValueError("backend dependency readback mismatch")
    path = _manifest_path(digest)
    store.put(path, manifest)
    if store.get(path) != manifest:
        raise ValueError("backend manifest readback mismatch")
    return _report(digest, len(dependencies), getattr(store, "name", "unknown"), True)


def restore_batch(store, digest):
    """Read-only independent byte restoration from a configured backend."""
    _, dependencies = _graph(lambda d: store.get(_manifest_path(d)),
                             lambda d: store.get(_object_path(d)), digest)
    return _report(digest, len(dependencies), getattr(store, "name", "unknown"), True)
