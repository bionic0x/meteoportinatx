"""Decode the frozen IFS native pilot without a new weather request."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import zipfile

ARTIFACT_SHA = "a4164710272131e531a1e8360e38313b8f7f779b280638b5a5b631fb436601be"
ARTIFACT_SIZE = 3482284
POINT = (42.52, 2.04)
PARAMS = {"strd": (175, ("Jm**-2",)), "ssrd": (169, ("Jm**-2",)),
          "skt": (235, ("K",)), "asn": (32, ("(0-1)", "1", "~")),
          "sd": (141, ("mofwaterequivalent", "m")), "rsn": (33, ("kgm**-3",))}
KEYS = ("shortName", "paramId", "centre", "dataDate", "dataTime",
        "typeOfLevel", "stepType", "stepUnits", "startStep", "endStep", "units")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def validate(meta, param, lead):
    code, units = PARAMS[param]
    if (meta["shortName"] != param or meta["paramId"] != code or meta["centre"] != "ecmf"
            or meta["dataDate"] != 20261218 or meta["dataTime"] != 600
            or meta["typeOfLevel"] != "surface" or meta["stepUnits"] != 1
            or meta["endStep"] != lead or meta["units"].replace(" ", "") not in units):
        raise ValueError("identity, units or cycle mismatch")
    if param in ("strd", "ssrd"):
        if meta["stepType"] != "accum" or not 0 <= meta["startStep"] < lead:
            raise ValueError("unsupported radiation interval")
    elif meta["stepType"] != "instant" or meta["startStep"] != lead:
        raise ValueError("unsupported state statistic")


def interval(a, b):
    """Only difference overlapping cumulative energy with a common origin."""
    ma, mb = a["metadata"], b["metadata"]
    if any(ma[k] != mb[k] for k in ("shortName", "paramId", "centre", "dataDate", "dataTime",
                                       "typeOfLevel", "stepType", "stepUnits", "units", "startStep")):
        raise ValueError("incompatible accumulation")
    if a["native_lat"] != b["native_lat"] or a["native_lon"] != b["native_lon"]:
        raise ValueError("different native cells")
    hours = mb["endStep"]-ma["endStep"]
    if hours <= 0 or ma["stepType"] != "accum":
        raise ValueError("invalid interval")
    value = (b["value"]-a["value"])/(hours*3600)
    if not math.isfinite(value) or not 0 <= value <= 1600:
        raise ValueError("nonphysical flux")
    return {"field": ma["shortName"], "start_lead_h": ma["endStep"],
            "end_lead_h": mb["endStep"], "mean_w_m2": value,
            "hourly_mean": hours == 1, "source_sha256": [a["sha256"], b["sha256"]]}


def decode(raw, param, lead):
    import eccodes as ec
    gid = ec.codes_new_from_message(raw)
    try:
        meta = {k: ec.codes_get(gid, k) for k in KEYS}
        validate(meta, param, lead)
        point = ec.codes_grib_find_nearest(gid, *POINT)[0]
        v = float(point["value"])
        if not math.isfinite(v) or point["distance"] > 25 or v < 0:
            raise ValueError("missing, negative or distant sample")
        if param == "asn" and v > 1:
            raise ValueError("invalid albedo")
        if param == "skt" and not 180 <= v <= 350:
            raise ValueError("invalid skin temperature")
        if param == "rsn" and v > 917:
            raise ValueError("invalid snow density")
        return {"metadata": meta, "value": v, "native_lat": float(point["lat"]),
                "native_lon": float(point["lon"]), "distance_km": float(point["distance"]),
                "sha256": sha(raw)}
    finally:
        ec.codes_release(gid)


def run(source, out):
    raw = source.read_bytes()
    if len(raw) != ARTIFACT_SIZE or sha(raw) != ARTIFACT_SHA:
        raise ValueError("artifact identity mismatch")
    result = {"schema": "alp-ifs-native-decode/1", "retrospective": True,
              "operational": False, "artifact_sha256": ARTIFACT_SHA, "point": POINT,
              "fields": {}, "intervals": [], "errors": []}
    with zipfile.ZipFile(source) as z:
        if z.testzip() is not None or len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("invalid ZIP")
        manifest = json.loads(z.read("receipt.json"))
        for lead in (9, 12):
            rows = {}
            result["fields"][str(lead)] = rows
            for param in PARAMS:
                name = f"step{lead}-{param}.grib2"
                record = manifest["fields"][str(lead)]["fields"][param]
                data = z.read(name)
                if record["file"] != name or record["bytes"] != len(data) or record["sha256"] != sha(data):
                    raise ValueError("GRIB receipt mismatch")
                try:
                    rows[param] = decode(data, param, lead)
                except (ValueError, RuntimeError, KeyError) as exc:
                    result["errors"].append({"lead": lead, "field": param, "reason": str(exc)})
        for param in ("strd", "ssrd"):
            try:
                result["intervals"].append(interval(result["fields"]["9"][param], result["fields"]["12"][param]))
            except (ValueError, KeyError) as exc:
                result["errors"].append({"field": param, "reason": str(exc)})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    run(a.source, a.out)
