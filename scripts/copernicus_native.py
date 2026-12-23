"""CDS native acquisition candidate. Originals only; semantic QC is a separate gate."""
import argparse
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

DATASET = "reanalysis-era5-land"
VARIABLES = """2m_dewpoint_temperature 2m_temperature skin_temperature soil_temperature_level_1 soil_temperature_level_2 soil_temperature_level_3 soil_temperature_level_4 skin_reservoir_content volumetric_soil_water_layer_1 volumetric_soil_water_layer_2 volumetric_soil_water_layer_3 volumetric_soil_water_layer_4 surface_solar_radiation_downwards surface_thermal_radiation_downwards potential_evaporation runoff sub_surface_runoff surface_runoff total_evaporation 10m_u_component_of_wind 10m_v_component_of_wind surface_pressure total_precipitation""".split()
SNOW = """snow_albedo snow_cover snow_density snow_depth snow_depth_water_equivalent snowfall snowmelt temperature_of_snow_layer""".split()
PROFILES = {
    "alice": ([39.5, 1.0, 38.7, 2.0], VARIABLES,
              [(2025, 10, 15), (1977, 9, 23), (2025, 9, 30), (1977, 8, 31), (2025, 8, 31)]),
    "alp-pilot": ([43.1, 1.1, 42.0, 2.9], VARIABLES + SNOW, [(2025, 3, 2)]),
}
EVAPORATION_COMPONENTS = (
    "evaporation_from_the_top_of_canopy",
    "evaporation_from_bare_soil",
    "evaporation_from_open_water_surfaces_excluding_oceans",
    "evaporation_from_vegetation_transpiration",
)
# Identical historical date partitions, new request identities. Never modify alice.
PROFILES["alice-evap"] = (PROFILES["alice"][0], EVAPORATION_COMPONENTS, PROFILES["alice"][2])
LIMIT = 12000
MAX_BYTES = 100_000_000
RESERVE = 1_000_000_000


def count(req):
    return len(req["variable"]) * len(req["day"]) * len(req["time"])


def plan(profile):
    area, variables, periods = PROFILES[profile]
    n = min(20, LIMIT // (24 * len(variables)))
    for year, month, last in periods:
        for first in range(1, last + 1, n):
            end = min(first + n - 1, last)
            yield dict(variable=list(variables), year=str(year), month=f"{month:02d}",
                       day=[f"{d:02d}" for d in range(first, end + 1)],
                       time=[f"{h:02d}:00" for h in range(24)], area=list(area),
                       data_format="grib", download_format="unarchived")


def canonical(req):
    # The API may represent scalar selections as single-element lists.
    out = {}
    for key, value in req.items():
        if key == "area":
            out[key] = [float(v) for v in value]
        else:
            out[key] = sorted(str(v) for v in (value if isinstance(value, list) else [value]))
    return out


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, indent=2) + "\n").encode()


def request_id(req):
    return digest(encode({"dataset": DATASET, "request": canonical(req)}))


def paths(req):
    base = f"copernicus/cds/v1/{DATASET}/{request_id(req)}"
    return base + ".grib", base + ".receipt.json"


def grib_count(raw):
    pos, messages = 0, 0
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("empty or oversized original")
    while pos < len(raw):
        header = raw[pos:pos + 8]
        if len(header) != 8 or header[:4] != b"GRIB":
            raise ValueError("invalid GRIB header")
        if header[7] == 1:
            length, minimum = int.from_bytes(header[4:7], "big"), 12
        elif header[7] == 2:
            length, minimum = int.from_bytes(raw[pos + 8:pos + 16], "big"), 20
        else:
            raise ValueError("unsupported GRIB edition")
        end = pos + length
        if length < minimum or end > len(raw) or raw[end - 4:end] != b"7777":
            raise ValueError("truncated GRIB")
        messages += 1
        pos = end
    return messages


def read_checked(store, path):
    meta = store.stat(path)
    if meta is None:
        return None
    if not 0 < meta["size"] <= MAX_BYTES:
        raise ValueError("invalid archive size")
    raw = store.get(path)
    if len(raw) != meta["size"] or digest(raw) != meta["sha256"]:
        raise ValueError("Drive readback mismatch")
    return raw


def receipt(req, raw, remote_id):
    messages = grib_count(raw)
    if messages != count(req):
        raise ValueError("GRIB count differs from request")
    return {"schema": 1, "dataset": DATASET, "request": canonical(req),
            "request_sha256": request_id(req), "remote_job_id": remote_id,
            "sha256": digest(raw), "bytes": len(raw), "grib_messages": messages,
            "status": "ORIGINAL_FRAMING_COUNT_HASH_VERIFIED_SEMANTIC_QC_PENDING",
            "operational": False}


def restore(store, req):
    original, record = paths(req)
    raw = read_checked(store, original)
    rec = read_checked(store, record)
    if rec is None:
        if raw is not None:
            raise ValueError("orphan original: preserve and reconcile manually")
        return None
    if raw is None:
        raise ValueError("receipt without original")
    obj = json.loads(rec)
    if obj != receipt(req, raw, obj["remote_job_id"]):
        raise ValueError("archive receipt mismatch")
    return obj


def preserve(store, req, raw, remote_id):
    from archive_store import check_quota
    obj = receipt(req, raw, remote_id)
    original, record = paths(req)
    existing = restore(store, req)
    if existing is not None:
        if existing["sha256"] != obj["sha256"] or existing["bytes"] != obj["bytes"]:
            raise ValueError("different original for existing request; preserve both outside archive")
        return existing
    if check_quota(store.quota(), len(raw) + RESERVE) is not True:
        raise RuntimeError("Drive quota unknown or insufficient")
    store.put(original, raw)
    if read_checked(store, original) != raw:
        raise RuntimeError("original readback failed")
    store.put(record, encode(obj))
    if restore(store, req) != obj:
        raise RuntimeError("receipt readback failed")
    return obj


def select_remote(client, req, allow_submit):
    """Reuse exact jobs. Fail closed if there are other active CDS jobs."""
    active = client.get_jobs(limit=100, status=["accepted", "running"]).json["jobs"]
    if len(active) >= 100:
        return None, "ACTIVE_QUEUE_INVENTORY_INCOMPLETE"
    for job in active:
        if job.get("processID") == DATASET:
            remote = client.get_remote(job["jobID"])
            if canonical(remote.request) == canonical(req):
                return remote, "EXISTING_ACTIVE"
    if active:
        return None, "QUEUE_BUSY"
    done = client.get_jobs(limit=100, sortby="-created", status=["successful"]).json["jobs"]
    for job in done:
        if job.get("processID") == DATASET:
            remote = client.get_remote(job["jobID"])
            if canonical(remote.request) == canonical(req):
                return remote, "EXISTING_SUCCESSFUL"
    if not allow_submit:
        return None, "NO_EXISTING_JOB"
    return client.submit(DATASET, req), "SUBMITTED"


def acquire(client, store, profile, allow_submit=False, max_blocks=1, max_wait=300, semantic=False):
    from archive_store import check_quota
    reports = []
    attempted = 0

    def semantic_report(req, raw):
        if not semantic or profile not in ("alice", "alice-evap"):
            return {"state": "NOT_EXECUTED", "operational": False}
        try:
            from cds_semantic_qc import audit
            return audit(raw, req)
        except Exception as exc:
            return {"state": "UNKNOWN", "error_type": type(exc).__name__, "operational": False}

    for req in plan(profile):
        obj = restore(store, req)
        if obj:
            reports.append({"status": "VERIFIED_EXISTING", "receipt": obj,
                            "semantic_qc": semantic_report(req, read_checked(store, paths(req)[0])) if semantic else {"state": "NOT_EXECUTED", "operational": False}})
            continue
        if attempted >= max_blocks:
            break
        if check_quota(store.quota(), MAX_BYTES + RESERVE) is not True:
            raise RuntimeError("Drive quota unknown or insufficient before CDS")
        attempted += 1
        remote, state = select_remote(client, req, allow_submit)
        if remote is None:
            reports.append({"status": state, "request_sha256": request_id(req)})
            break
        deadline = time.monotonic() + max_wait
        while remote.status in ("accepted", "running") and time.monotonic() < deadline:
            time.sleep(min(30, max(0, deadline - time.monotonic())))
        if remote.status != "successful":
            reports.append({"status": "REMOTE_NOT_READY", "remote_status": remote.status,
                            "request_sha256": request_id(req), "remote_job_id": remote.request_id})
            break
        with tempfile.TemporaryDirectory() as work:
            target = Path(work) / "original.grib"
            remote.download(str(target))
            if target.stat().st_size > MAX_BYTES:
                raise ValueError("oversized original")
            raw = target.read_bytes()
            obj = preserve(store, req, raw, remote.request_id)
        reports.append({"status": "VERIFIED_NEW", "receipt": obj,
                        "semantic_qc": semantic_report(req, raw)})
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, default="alice")
    parser.add_argument("--mode", choices=["plan", "adopt", "acquire"], default="plan")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--semantic-qc", action="store_true")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    requests = list(plan(args.profile))
    if args.mode == "plan":
        result = {"status": "PLAN_ONLY", "dataset": DATASET, "profile": args.profile,
                  "requests": requests, "fields": sum(count(r) for r in requests)}
    else:
        if (os.environ.get("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
                or os.environ.get("GITHUB_REF") != "refs/heads/release/0.8.0-dev"
                or os.environ.get("GITHUB_EVENT_NAME") not in ("push", "workflow_dispatch")):
            raise SystemExit("authenticated execution restricted to trusted release branch")
        if os.environ.get("GDRIVE_FOLDER_ID") != "1D7toYWSe_ta-45Y8OCv1SN2RvDLopO1w":
            raise SystemExit("authorized archive required")
        if not os.environ.get("CDSAPI_KEY"):
            raise SystemExit("CDSAPI_KEY unavailable")
        from ecmwf.datastores import Client
        from archive_store import GDriveStore
        try:
            with tempfile.TemporaryDirectory() as state:
                store = GDriveStore(state_dir=state)
                client = Client(url="https://cds.climate.copernicus.eu/api",
                                key=os.environ["CDSAPI_KEY"], progress=False)
                result = {"profile": args.profile, "reports": acquire(
                    client, store, args.profile, allow_submit=args.mode == "acquire", semantic=args.semantic_qc)}
        except Exception as exc:
            # Do not publish provider error bodies or signed download URLs.
            result = {"status": "FAILED", "error_type": type(exc).__name__}
            args.out.write_bytes(encode(result))
            return 1
    args.out.write_bytes(encode(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
