"""Frozen-cycle IFS radiation coverage, native three-hour intervals only."""
import argparse
import json
import time
from pathlib import Path

from alp_ifs_native_decode import decode, interval, sha
from geo05_grandvalira_ifs_fields import ROOT, select, read_index, read_field

LEADS = tuple(range(3, 73, 3))
FIELDS = ("strd", "ssrd")
BUDGET = 32 * 1024 * 1024


def native_interval(previous, current, lead):
    meta = current["metadata"]
    if meta["endStep"] != lead or meta["stepType"] != "accum":
        raise ValueError("invalid native accumulation")
    if meta["startStep"] == lead-3:
        value = current["value"] / 10800
        if not 0 <= value <= 1600:
            raise ValueError("nonphysical flux")
        return {"field": meta["shortName"], "start_lead_h": lead-3, "end_lead_h": lead,
                "mean_w_m2": value, "hourly_mean": False,
                "source_sha256": [current["sha256"]], "method": "native_three_hour_accumulation"}
    if previous is None or previous["metadata"]["endStep"] != lead-3:
        raise ValueError("missing adjacent native accumulation")
    result = interval(previous, current)
    if result["end_lead_h"]-result["start_lead_h"] != 3:
        raise ValueError("not a three-hour interval")
    return {**result, "method": "difference_same_origin_accumulations"}


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    receipt = {"schema": "alp-ifs-radiation-72h/1", "cycle_utc": "2026-12-18T06:00:00Z",
               "retrospective": True, "operational": False, "expected_intervals": 24,
               "expected_field_intervals": 48, "leads": {}, "intervals": [], "errors": []}
    prior = {}
    total = 0
    stopped = False
    for lead in LEADS:
        entry = {"fields": {}}
        receipt["leads"][str(lead)] = entry
        if stopped:
            entry["status"] = "NOT_REQUESTED_AFTER_STOP"
            continue
        prefix = ROOT+f"20261218060000-{lead}h-oper-fc"
        try:
            time.sleep(2)
            idx = read_index(prefix+".index")
            (out/f"step{lead}.index").write_bytes(idx)
            entry["index_sha256"] = sha(idx)
        except (OSError, ValueError) as exc:
            code = getattr(exc, "code", None)
            entry.update(status="UNKNOWN", error_type=type(exc).__name__, http_status=code)
            if code in (403, 429):
                stopped = True
            continue
        for param in FIELDS:
            row = {"status": "UNKNOWN"}
            entry["fields"][param] = row
            if stopped:
                row["status"] = "NOT_REQUESTED_AFTER_STOP"
                continue
            try:
                match = select(idx, lead, param)
                if match is None:
                    row["status"] = "NOT_IN_INDEX"
                    continue
                length = match["_length"]
                if total+length > BUDGET:
                    row["status"] = "BYTE_BUDGET_EXCEEDED"
                    stopped = True
                    continue
                time.sleep(2)
                raw, content_range = read_field(prefix+".grib2", match["_offset"], length)
                total += len(raw)
                path = out/f"step{lead}-{param}.grib2"
                path.write_bytes(raw)
                row.update(file=path.name, bytes=len(raw), sha256=sha(raw), content_range=content_range,
                           index_record=match)
                current = decode(raw, param, lead)
                row.update(status="DECODED", decoded=current)
                try:
                    receipt["intervals"].append(native_interval(prior.get(param), current, lead))
                except (ValueError, KeyError) as exc:
                    receipt["errors"].append({"lead": lead, "field": param, "reason": str(exc)})
                prior[param] = current
            except (OSError, ValueError, RuntimeError, KeyError) as exc:
                code = getattr(exc, "code", None)
                row.update(error_type=type(exc).__name__, http_status=code)
                if code in (403, 429):
                    stopped = True
    pairs = {(r["end_lead_h"], r["field"]) for r in receipt["intervals"]}
    receipt.update(grib_bytes=total, valid_field_intervals=len(pairs),
                   complete_intervals=sum(all((lead, p) in pairs for p in FIELDS) for lead in LEADS),
                   unknown_field_intervals=[{"end_lead_h": lead, "field": p} for lead in LEADS
                                            for p in FIELDS if (lead, p) not in pairs])
    (out/"receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False)+"\n")
    print(json.dumps({k: receipt[k] for k in ("valid_field_intervals", "expected_field_intervals",
          "complete_intervals", "expected_intervals", "grib_bytes", "unknown_field_intervals", "errors")}))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    run(p.parse_args().out)
