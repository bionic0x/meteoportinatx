"""One-shot raw native precipitation capture for the frozen IFS72 cycle."""
import argparse
import http.client
import json
import math
import time
from pathlib import Path

from alp_ifs_native_decode import POINT, KEYS, sha
from alp_ifs72_atmospheric_endpoints import INDEX_SHA, CELL, LEADS
from alp_ifs72_selective_mirror import prefix, request, verify_anchor, StopAcquisition
from geo05_grandvalira_ifs_fields import read_index, read_field, select

INDEXES = {0: "80cd7ef837e6507696d27d467af8a10b30a6b98e3d5dc72d8f97cf465d7a265e",
           **INDEX_SHA}
PARAMS = {"tp": 228, "sf": 144}
BUDGET = 24 * 1024 * 1024
DEADLINE = 720
SOURCE_SHA = "a44d6fcf2d1cc75d014d0d7ffe79b78ae4cdc4f8fb3f2c8e21934a4f0cf686f3"


def verify_index(raw, lead):
    if sha(raw) != INDEXES[lead]:
        raise ValueError("index differs from frozen atmosphere archive")


def validate(meta, param, lead):
    if (meta["shortName"] != param or meta["paramId"] != PARAMS[param]
            or meta["centre"] != "ecmf" or meta["dataDate"] != 20261218
            or meta["dataTime"] != 600 or meta["typeOfLevel"] != "surface"
            or meta["stepUnits"] != 1 or meta["endStep"] != lead
            or meta["stepType"] != "accum"
            or not 0 <= meta["startStep"] <= lead):
        raise ValueError("native precipitation identity or temporal statistic differs")
    if lead and meta["startStep"] == lead:
        raise ValueError("zero-length precipitation accumulation")


def decode(raw, param, lead):
    import eccodes as ec
    gid = ec.codes_new_from_message(raw)
    try:
        meta = {k: ec.codes_get(gid, k) for k in KEYS}
        validate(meta, param, lead)
        p = ec.codes_grib_find_nearest(gid, *POINT)[0]
        cell = [float(p["lat"]), float(p["lon"])]
        value = float(p["value"])
        if (cell != CELL or not math.isfinite(p["distance"]) or p["distance"] > 25
                or not math.isfinite(value) or not 0 <= value <= 5000):
            raise ValueError("invalid native sample")
        # Retain exact native units and packing error; no implicit water-equivalent conversion.
        packing = {}
        for k in ("packingType", "bitsPerValue", "binaryScaleFactor", "decimalScaleFactor", "packingError"):
            if ec.codes_is_defined(gid, k):
                v = ec.codes_get(gid, k)
                if isinstance(v, float) and not math.isfinite(v):
                    raise ValueError("nonfinite packing metadata")
                packing[k] = v
        return {"metadata": meta, "packing": packing, "value": value,
                "native_cell": cell, "distance_km": float(p["distance"]), "sha256": sha(raw)}
    finally:
        ec.codes_release(gid)


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    receipt = {"schema": "alp-ifs72-native-precipitation/1", "cycle_utc": "2026-12-18T06:00:00Z",
               "operational": False, "native_cell": CELL, "source_atmosphere_sha256": SOURCE_SHA,
               "expected_fields": 50, "anchor": {}, "leads": {}, "grib_bytes": 0,
               "derived_precipitation": None, "derived_phase": None}
    deadline = time.monotonic() + DEADLINE
    stopped = False
    try:
        receipt["grib_bytes"] += verify_anchor("ecmwf", out, receipt["anchor"])
    except (OSError, ValueError, RuntimeError, KeyError, http.client.HTTPException) as exc:
        receipt["anchor"].update(status="UNVERIFIED", error_type=type(exc).__name__)
        stopped = True
    for lead in LEADS:
        e = {"fields": {p: {"status": "UNKNOWN"} for p in PARAMS}}
        receipt["leads"][str(lead)] = e
        if stopped or time.monotonic() >= deadline:
            e["status"] = "NOT_REQUESTED_AFTER_STOP"
            continue
        base = prefix("ecmwf", lead)
        try:
            idx = request(read_index, (base + ".index",), e.setdefault("index_attempts", []))
            verify_index(idx, lead)
            e["index_sha256"] = sha(idx)
            (out / f"step{lead}.index").write_bytes(idx)
        except StopAcquisition as exc:
            e.update(status="STOPPED", reason=str(exc))
            stopped = True
            continue
        except (OSError, ValueError, KeyError, http.client.HTTPException) as exc:
            e.update(status="INDEX_UNKNOWN", error_type=type(exc).__name__)
            continue
        for param, item in e["fields"].items():
            if stopped or time.monotonic() >= deadline:
                item["status"] = "NOT_REQUESTED_AFTER_STOP"
                continue
            try:
                match = select(idx, lead, param)
                if match is None:
                    item["status"] = "NOT_IN_INDEX"
                    continue
                length = match["_length"]
                if receipt["grib_bytes"] + length > BUDGET:
                    item["status"] = "BYTE_BUDGET_EXCEEDED"
                    stopped = True
                    continue
                raw, header = request(read_field, (base + ".grib2", match["_offset"], length),
                                      item.setdefault("attempts", []))
                receipt["grib_bytes"] += len(raw)
                path = out / f"step{lead}-{param}.grib2"
                path.write_bytes(raw)
                item.update(file=path.name, bytes=len(raw), sha256=sha(raw), index_record=match,
                            content_range=header, status="RAW_VERIFIED")
                item.update(decoded=decode(raw, param, lead), status="DECODED")
            except StopAcquisition as exc:
                item.update(status="STOPPED", reason=str(exc))
                stopped = True
            except (OSError, ValueError, RuntimeError, KeyError, http.client.HTTPException) as exc:
                item.update(error_type=type(exc).__name__, reason=str(exc))
    receipt["raw_fields"] = sum("sha256" in x for e in receipt["leads"].values() for x in e["fields"].values())
    receipt["decoded_fields"] = sum(x["status"] == "DECODED" for e in receipt["leads"].values() for x in e["fields"].values())
    receipt["missing_fields"] = [{"lead": int(k), "field": p} for k, e in receipt["leads"].items()
                                 for p, x in e["fields"].items() if x["status"] != "DECODED"]
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    print(json.dumps({k: receipt[k] for k in ("raw_fields", "decoded_fields", "expected_fields", "missing_fields", "grib_bytes")}))
    return receipt


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    run(p.parse_args().out)
