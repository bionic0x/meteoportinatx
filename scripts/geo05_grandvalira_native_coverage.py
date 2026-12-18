#!/usr/bin/env python3
"""Replay archived Grandvalira profiles at exact sample elevations, never call a provider."""
import argparse
import hashlib
import json
import statistics
import zipfile
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

from alp_microclimate import column, interpolate, finite, utc, wet_bulb_psychro
from weather_core import pressure_hpa_at


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def verify_plan(plan_raw, receipt):
    if sha(plan_raw) != receipt["plan_sha256"]:
        raise ValueError("Thermal plan hash mismatch")
    plan = json.loads(plan_raw)
    samples = defaultdict(list)
    if len({s["id"] for s in plan["samples"]}) != len(plan["samples"]):
        raise ValueError("Duplicate sample ID")
    for s in plan["samples"]:
        if not finite(s["z_m"]):
            raise ValueError("Missing sample elevation")
        samples[s["cell"]].append(s)
    if set(samples) != set(receipt["cells"]):
        raise ValueError("Request cell mismatch")
    for k, ss in samples.items():
        lat, lon, n = receipt["cells"][k]
        if len(ss) != n or abs(plan["cells"][k]["lat"]-lat)>1e-8 or abs(plan["cells"][k]["lon"]-lon)>1e-8:
            raise ValueError("Sample cell count or coordinate mismatch")
    return samples


def sample_column(row, model, i):
    pts = column(row, model, i)
    return pts if pts and pts[0][4] == "surface" else []


def missing_reason(pts, z):
    if not pts:
        return "no_anchored_column"
    if z < pts[0][0]:
        return "below_surface"
    if z > pts[-1][0]:
        return "above_profile"
    return "vertical_gap"


def evaluate(native_zip, thermal_zip):
    with zipfile.ZipFile(native_zip) as nz, zipfile.ZipFile(thermal_zip) as tz:
        if nz.testzip() is not None or tz.testzip() is not None:
            raise ValueError("ZIP CRC mismatch")
        receipt = json.loads(nz.read("receipt.json"))
        raw = tz.read("thermal-plan.json")
        samples = verify_plan(raw, receipt)
        last = max(utc(c["acquired_utc"]) for m in receipt["models"].values()
                   for c in m["cells"].values() if "acquired_utc" in c)
        start = last.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        times = [start+timedelta(hours=i) for i in range(72)]
        result = {"source_sha256": {"native_zip": sha(native_zip.read_bytes()),
                  "thermal_zip": sha(thermal_zip.read_bytes()), "plan": sha(raw)},
                  "start_utc": start.isoformat(), "hours": len(times), "models": {},
                  "method": "ALP anchored native column, common 72h axis, no fill; pressure-only sensitivity",
                  "operational": False}
        for model, record in receipt["models"].items():
            stable = record.get("requested_cycle") and record.get("requested_cycle") == record.get("cycle_after")
            allowed = stable and record["status"] in ("CAPTURED_UNATTESTED", "UNKNOWN_NO_VERTICAL_COVERAGE")
            n = sum(map(len, samples.values()))
            rr = {"status": record["status"], "requested_cycle": record.get("requested_cycle"),
                  "samples": n, "expected": n*len(times), "known": 0, "missing": Counter(),
                  "by_kind": {}, "by_cell": {}, "threshold_disagreements": {"-2": 0, "-4": 0},
                  "cold_hours": {"-2": 0, "-4": 0}}
            diffs = []
            for cell, ss in samples.items():
                c = record["cells"].get(cell, {})
                cols = {}
                if allowed and "response_sha256" in c:
                    payload = nz.read(f"{model}-{cell.replace(':','-')}.json")
                    if sha(payload) != c["response_sha256"]:
                        raise ValueError("Raw response hash mismatch")
                    row = json.loads(payload)
                    if row.get("utc_offset_seconds") != 0:
                        raise ValueError("Non-UTC provider response")
                    axis = [utc(t) for t in row["hourly"]["time"]]
                    if axis != sorted(set(axis)):
                        raise ValueError("Invalid source time axis")
                    idx = {t:i for i,t in enumerate(axis)}
                    cols = {t:sample_column(row,model,idx[t]) for t in times if t in idx}
                known = 0
                for s in ss:
                    z = s["z_m"] + 2
                    bk = rr["by_kind"].setdefault(s["kind"], {"known":0,"expected":0})
                    bk["expected"] += len(times)
                    for t in times:
                        if not allowed:
                            rr["missing"]["unverified_cycle"] += 1
                            continue
                        if t not in cols:
                            rr["missing"]["missing_response_or_hour"] += 1
                            continue
                        pts = cols[t]
                        value = interpolate(pts,z)
                        if value is None:
                            rr["missing"][missing_reason(pts,z)] += 1
                            continue
                        w = value["tw_c"]
                        ws = wet_bulb_psychro(value["t_c"],value["td_c"],pressure_hpa_at(z))
                        if not finite(w) or not finite(ws):
                            rr["missing"]["invalid_tw"] += 1
                            continue
                        diffs.append(abs(w-ws))
                        known += 1
                        bk["known"] += 1
                        for threshold in (-2,-4):
                            k = str(threshold)
                            rr["threshold_disagreements"][k] += int((w<=threshold)!=(ws<=threshold))
                            rr["cold_hours"][k] += int(w<=threshold)
                rr["known"] += known
                rr["by_cell"][cell] = {"known":known,"expected":len(ss)*len(times)}
            rr["pressure_abs_delta_c"] = {"median":statistics.median(diffs),"max":max(diffs)} if diffs else None
            if not rr["known"]:
                rr["cold_hours"] = rr["threshold_disagreements"] = None
            if rr["known"]+sum(rr["missing"].values()) != rr["expected"]:
                raise ValueError("Coverage accounting mismatch")
            result["models"][model] = rr
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("native-zip","thermal-zip","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    a = parser.parse_args()
    result = evaluate(a.native_zip,a.thermal_zip)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({m:{"known":v["known"],"expected":v["expected"]} for m,v in result["models"].items()}))


if __name__ == "__main__":
    main()
