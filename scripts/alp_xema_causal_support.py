"""Research-only XEMA antecedents from immutable private March context.

XEMA data_lectura labels interval START (UTC), not interval end:
https://analisi.transparenciacatalunya.cat/d/nzvn-apee
The containing interval is context only, never antecedent. No provider calls.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import unittest

UTC = timezone.utc
STEP = timedelta(minutes=30)
START = datetime(2026, 3, 13, 6, tzinfo=UTC)
END = START + 120 * STEP
ANCHORS = {"110": "2026-03-14T06:00:08.778000+00:00",
           "132": "2026-03-15T17:46:07.745000+00:00"}
STATIONS = ("Z3", "Z9", "ZD")
UNITS = {"32": "°C", "33": "%", "35": "mm", "36": "W/m²", "38": "cm"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode()


def utc(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    require(t.utcoffset() == timedelta(0), "non-UTC or naive timestamp")
    return t


def support(anchor):
    t = utc(anchor)
    cut = t.replace(minute=(t.minute // 30) * 30, second=0, microsecond=0)
    return cut - 48 * STEP, cut, t


def compute(context):
    require(context.get("station_context_only") is True and
            context.get("operational") is False and
            context.get("physical_validation") is False and
            context.get("expected_per_variable") == 120 and
            utc(context["start_utc"]) == START and utc(context["end_utc"]) == END,
            "unexpected private context contract")
    require(set(context["stations"]) == set(STATIONS), "station roster")
    stamps = [START + i * STEP for i in range(120)]
    data = {}
    for station in STATIONS:
        series = context["stations"][station]
        require(set(series) == set(UNITS), "variable roster")
        data[station] = {}
        for code, unit in UNITS.items():
            v = series[code]
            require(v["unit"] == unit and len(v["samples"]) == 120, "series contract")
            seq = {}
            for expected, sample in zip(stamps, v["samples"]):
                t, value = utc(sample["time_utc"]), sample["value"]
                require(t == expected, "missing, duplicate or displaced timestamp")
                require(value is None or (type(value) in (float, int) and math.isfinite(value)), "bad value")
                seq[t] = value
            data[station][code] = seq
    tracks = {}
    for orbit, anchor in ANCHORS.items():
        a, b, t = support(anchor)
        require(START <= a < b <= t < END, "anchor outside context")
        times = [a + i * STEP for i in range(48)]
        require(times[-1] + STEP == b and b <= t, "antecedent support")
        result = {}
        for station, series in data.items():
            result[station] = {}
            for code, seq in series.items():
                values = [seq[x] for x in times]
                valid = [v for v in values if v is not None]
                complete = len(valid) == 48
                row = dict(expected=48, valid=len(valid), complete=complete,
                           minimum=min(valid) if valid else None, maximum=max(valid) if valid else None)
                if code == "32":
                    row["air_positive_degree_hour_proxy"] = math.fsum(max(v, 0) * .5 for v in valid) if complete else None
                if code == "35":
                    row["precipitation_total_mm"] = math.fsum(valid) if complete else None
                if code == "38":
                    row["endpoint_snow_change_cm"] = values[-1] - values[0] if complete else None
                result[station][code] = row
        tracks[orbit] = dict(start_utc=a.isoformat(), end_utc_exclusive=b.isoformat(),
                             sensing_start_utc=t.isoformat(), lag_seconds=(t-b).total_seconds(),
                             containing_interval_excluded=True, stations=result)
    return dict(schema="alp-xema-causal-support/1", tracks=tracks, station_context_only=True,
                pixel_regime="UNKNOWN", operational=False, physical_validation=False, ledger_eligible=False)


def fixture(value=1.0):
    return dict(start_utc=START.isoformat(), end_utc=END.isoformat(), expected_per_variable=120,
                station_context_only=True, operational=False, physical_validation=False,
                stations={s: {k: dict(unit=u, samples=[dict(time_utc=(START+i*STEP).isoformat(), value=value)
                           for i in range(120)]) for k, u in UNITS.items()} for s in STATIONS})


class Tests(unittest.TestCase):
    def test_windows(self):
        r = compute(fixture())
        self.assertEqual(r["tracks"]["110"]["end_utc_exclusive"], "2026-03-14T06:00:00+00:00")
        self.assertEqual(r["tracks"]["132"]["end_utc_exclusive"], "2026-03-15T17:30:00+00:00")
        self.assertEqual(r["tracks"]["110"]["stations"]["Z3"]["35"]["precipitation_total_mm"], 48)

    def test_exclude_containing(self):
        f = fixture()
        for i in (48, 119):
            f["stations"]["Z3"]["35"]["samples"][i]["value"] = 9999
        for row in compute(f)["tracks"].values():
            self.assertEqual(row["stations"]["Z3"]["35"]["precipitation_total_mm"], 48)

    def test_missing_is_unknown(self):
        f = fixture()
        f["stations"]["Z3"]["35"]["samples"][2]["value"] = None
        row = compute(f)["tracks"]["110"]["stations"]["Z3"]["35"]
        self.assertEqual(row["valid"], 47)
        self.assertIsNone(row["precipitation_total_mm"])

    def test_bad_timestamp(self):
        f = fixture()
        f["stations"]["Z3"]["32"]["samples"][2]["time_utc"] = START.isoformat()
        with self.assertRaises(ValueError):
            compute(f)

    def test_utc_and_no_promotion(self):
        with self.assertRaises(ValueError):
            support("2026-03-14T06:00:00+01:00")
        self.assertEqual(compute(fixture())["pixel_regime"], "UNKNOWN")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.self_test:
        raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful())
    if args.source is None or args.out is None or args.sha256 is None:
        parser.error("--source, --sha256, --out required")
    raw = args.source.read_bytes()
    require(sha(raw) == args.sha256, "source hash mismatch")
    result = compute(json.loads(raw))
    result["source_sha256"] = sha(raw)
    encoded = canonical(result)
    with args.out.open("xb") as stream:
        stream.write(encoded)
    print(json.dumps({"status": "TEMPORAL_SUPPORT_REPLAY", "sha256": sha(encoded),
                      "coverage": {k: sum(v["valid"] for s in t["stations"].values() for v in s.values())
                                   for k, t in result["tracks"].items()}, "operational": False}))
