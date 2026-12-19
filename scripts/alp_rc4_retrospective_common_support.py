"""Local diagnostic M0/M1 comparison for the immutable 19 Dec RC4 replay.

No provider requests, prospective scoring, wet-bulb targets or operational promotion.
"""
from collections import defaultdict
from datetime import timedelta
import argparse
import json
import math
from pathlib import Path

from alp_rc4 import utc, clock
from alp_xema_station_profile import digest, finite, observed_hourly_temperature, MATURITY_H

REPLAY_SHA = "36ebe61a0f0a0c814f05afa005d15afc805729105aea452e1d7e791798c18476"
HOUR = timedelta(hours=1)
MATURITY = timedelta(hours=MATURITY_H)


def checked(raw, expected):
    if digest(raw) != expected:
        raise ValueError("input SHA-256 mismatch")
    return json.loads(raw)


def diagnostic(replay_raw, replay_sha, obs_raw, obs_sha, meta_raw, meta_sha, asof):
    replay = checked(replay_raw, replay_sha)
    observations = checked(obs_raw, obs_sha)
    metadata = checked(meta_raw, meta_sha)
    if (replay.get("schema") != "alp-rc4-retrospective-baseline-replay/1"
            or any(replay.get(k) is not False for k in (
                "observation_matching_executed", "independent_prospective_time_verified",
                "scientific_skill_verified", "operational"))):
        raise ValueError("unexpected retrospective replay contract")
    cutoff = utc(replay["original_readback_at_utc"])
    if asof.utcoffset() != timedelta(0) or asof < cutoff:
        raise ValueError("invalid evaluation cutoff")
    if not isinstance(observations, list) or len(observations) >= 5000 or not isinstance(metadata, list):
        raise ValueError("invalid or potentially truncated observation input")

    by_station = defaultdict(list)
    identities = set()
    for rec in replay["records"]:
        a, b = utc(rec["valid_from_utc"]), utc(rec["valid_to_utc"])
        cycle = utc(rec["cycle_requested_utc"])
        identity = (rec["model"], rec["station_id"], cycle, a, b)
        if (identity in identities or not cycle <= cutoff < a
                or b-a != HOUR or a.minute or a.second or a.microsecond
                or utc(rec["matures_no_earlier_than_utc"]) != b+MATURITY
                or rec.get("score_eligible") is not False or rec.get("observed_c") is not None
                or not all(finite(rec[k]) and -100 < rec[k] < 60 for k in ("raw_c", "fixed_c"))):
            raise ValueError("invalid or duplicate baseline record")
        identities.add(identity)
        by_station[rec["station_id"]].append((rec, a, b, cycle))
    support = sum(s["common_raw_fixed"] for m in replay["counts"].values() for s in m.values())
    if len(identities) != support:
        raise ValueError("common support count differs")
    rows = []
    groups = defaultdict(list)
    for station, records in sorted(by_station.items()):
        start = min(a for _,a,_,_ in records)
        end = max(b for _,_,b,_ in records)
        reduced = observed_hourly_temperature(observations, metadata, station, start, end, asof)
        windows = {(utc(x["valid_from_utc"]), utc(x["valid_to_utc"])):x for x in reduced}
        for rec,a,b,cycle in records:
            obs = windows[a,b]
            row = {**rec, "observation_state": obs["state"],
                   "observed_c": obs["temperature_mean_c"], "score_eligible": False}
            rows.append(row)
            lead = (a-cycle)/HOUR
            band = "0-24" if lead < 24 else "24-72" if lead < 72 else "72+"
            groups[rec["model"],station,band].append(row)
    summaries = []
    for (model,station,band), group in sorted(groups.items()):
        valid = [r for r in group if r["observation_state"] == "VALID"]
        stats = {}
        for variant in ("raw","fixed"):
            errors = [r[variant+"_c"]-r["observed_c"] for r in valid]
            n = len(errors)
            stats[variant] = ({"bias_c":sum(errors)/n,"mae_c":sum(abs(x) for x in errors)/n,
                               "rmse_c":math.sqrt(sum(x*x for x in errors)/n)} if n else None)
        summaries.append({"model":model,"station_id":station,"lead_bin":band,
                          "candidate_hours":len(group),"common_diagnostic_hours":len(valid),
                          "not_mature_hours":sum(r["observation_state"]=="NOT_MATURE" for r in group),
                          "unknown_observation_hours":sum(r["observation_state"]=="UNKNOWN" for r in group),
                          "descriptive_errors":stats})
    return {"schema":"alp-rc4-retrospective-common-support/1",
            "source_replay_sha256":replay_sha,"observations_sha256":obs_sha,
            "metadata_sha256":meta_sha,"as_of_caller_utc":asof.isoformat(),
            "candidate_hours":len(rows),"groups":summaries,"rows":rows,
            "station_history_independently_verified":False,
            "observation_source_independently_authenticated":False,
            "independent_prospective_time_verified":False,
            "observed_tw_status":"BLOCKED_PRESSURE_REFERENCE_UNVERIFIED",
            "skill_verified":False,"ledger_eligible":False,"operational":False,
            "scope":"retrospective paired descriptive errors only; caller-pinned bytes, not independent observation or timestamp attestation"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("replay","observations","metadata","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    for name in ("observations-sha256","metadata-sha256","as-of"):
        parser.add_argument("--"+name,required=True)
    args = parser.parse_args()
    asof=utc(args.as_of)
    if asof > clock():
        raise ValueError("future evaluation cutoff")
    result=diagnostic(args.replay.read_bytes(),REPLAY_SHA,
                      args.observations.read_bytes(),args.observations_sha256,
                      args.metadata.read_bytes(),args.metadata_sha256,asof)
    payload=(json.dumps(result,sort_keys=True,allow_nan=False)+"\n").encode()
    with args.out.open("xb") as f:
        f.write(payload)
    print(json.dumps({"candidate_hours":result["candidate_hours"],"groups":result["groups"],
                      "sha256":digest(payload),"ledger_eligible":False,"skill_verified":False}))


if __name__=="__main__":
    main()
