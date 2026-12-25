"""XEMA 2023-2025, temperature and humidity of two stations, with quality control of unvalidated readings.

Meteocat labels a reading V (valid), T (validation started) or leaves it blank (not started), and does
not publish the ones it rejects. The owner accepted on 25-12-2026 to use T and blank readings after an own
control. Two results are always given: only V, and V plus the readings that pass. Readings are
requested by exact identifier: range queries time out. Every answer keeps its hash.
"""
import argparse
import hashlib
import json
import statistics
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

import nivo_observed_sources as base

NEIGHBOUR = "Z1"     # Bonaigua, 2262 m: only a reference for the daily difference
CHUNK = 450
ATTEMPTS, TIMEOUT_SECONDS = 3, 20   # a stalled connection is dropped early and asked again
BUDGET_SECONDS = 2100               # stop asking before the CI limit, so there is always a report
MAX_FAILURES = 3     # consecutive failed requests: stop asking an unavailable service
HALF = timedelta(minutes=30)
VARIABLES = "https://analisi.transparenciacatalunya.cat/resource/4fb2-n3yi.json?"+urlencode({"$limit": 5000})
# Fixed on the V readings of 2023 (YN, VS, Z1) and checked on those of 2025; see docs/NIVO-XEMA-MENSUAL.md.
QC = {
    "jump": {"32": 10., "33": 75.},          # change in 30 min; V maximum 6.8 C and 69 %
    "jump_pair_hours": 6,                    # everything between two jumps this close is rejected too
    "spike": {"32": 5., "33": 40.},          # isolated, against both sides; V maximum 2.9 C and 27 %
    "stuck": {"32": 24, "33": 24},           # equal consecutive readings (12 h)
    "stuck_humidity_below": 90.,             # saturated air does stay constant
    "daily_difference": {"YN": {"32": (-5., 14.), "33": (-52., 76.)}, "VS": {"32": (-4.5, 3.2), "33": (-48., 41.)}},
    "minimum_daily_readings": 40}


def month_ids(station, year, month):
    t, out = datetime(year, month, 1), []
    while t.month == month:
        out += [f"{station}{v}{t:%d%m%y%H%M}" for v in ("32", "33")]
        t += HALF
    return out


def url(ids):
    return base.XEMA+"?"+urlencode({"$where": "id in ("+",".join(f"'{i}'" for i in ids)+")", "$limit": 1000})


def fetch(address):
    """Bounded retries; public access, no credentials."""
    for attempt in range(1, ATTEMPTS+1):
        try:
            with base.urlopen(base.Request(address, headers={"User-Agent": "MeteoPortinatx research, bounded public access"}), timeout=TIMEOUT_SECONDS) as r:
                raw = r.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ValueError("response cap")
            return raw
        except (OSError, ValueError):
            if attempt == ATTEMPTS:
                return None
            time.sleep(2*attempt)


def parse(raw, asked):
    rows = json.loads(raw)
    if not isinstance(rows, list) or len({x["id"] for x in rows}) != len(rows) or not {x["id"] for x in rows} <= set(asked):
        raise ValueError("unexpected readings")
    for x in rows:
        if x["id"] != f"{x['codi_estacio']}{x['codi_variable']}{datetime.fromisoformat(x['data_lectura'][:19]):%d%m%y%H%M}" or x["codi_base"] != "SH":
            raise ValueError("identifier does not match its reading")
    return rows


def capture(out, get=fetch, clock=time.monotonic):
    """{(station, year, month): rows}; a month missing any answer is absent, never partial."""
    wanted = [(s, y, m) for y in base.YEARS for m in range(1, 13) for s in (*base.STATIONS, NEIGHBOUR)]
    months, sources, failures, began = {}, {}, 0, clock()
    with ThreadPoolExecutor(4) as pool:
        for key in wanted:
            name = "xema-{}-{}-{:02d}.json".format(*key)
            if failures >= MAX_FAILURES or clock()-began > BUDGET_SECONDS:
                sources[name] = {"status": "NOT_REQUESTED"}
                continue
            ids = month_ids(*key)
            parts = [ids[k:k+CHUNK] for k in range(0, len(ids), CHUNK)]
            answers = list(pool.map(lambda p: get(url(p)), parts))
            row = sources[name] = {"requests": len(parts), "failed": sum(a is None for a in answers),
                                   "answers_sha256": [None if a is None else hashlib.sha256(a).hexdigest() for a in answers]}
            failures = failures+1 if row["failed"] else 0
            try:
                if row["failed"]:
                    raise ValueError("missing answers")
                rows = [x for a, p in zip(answers, parts) for x in parse(a, p)]
            except (ValueError, KeyError, TypeError) as exc:
                row.update(status="UNKNOWN", reason=f"{type(exc).__name__}: {exc}"[:160])
                continue
            (out/name).write_text(json.dumps(rows, ensure_ascii=False)+"\n", encoding="utf-8")
            row.update(status="CAPTURED", readings=len(rows))
            months[key] = rows
            if key[0] == NEIGHBOUR:
                print(f"captured {key[1]}-{key[2]:02d} at {clock()-began:.0f} s", flush=True)
    return months, sources


def values(rows):
    """{variable: {time: value}} of numeric readings, whatever their label."""
    out = {"32": {}, "33": {}}
    for x in rows:
        try:
            out[x["codi_variable"]][datetime.fromisoformat(x["data_lectura"][:19])] = float(x["valor_lectura"])
        except (ValueError, TypeError, KeyError):
            continue
    return out


def suspicious(series, variable):
    """{time: test}. Every test sees the whole series, so a bad reading is also judged next to V ones."""
    out, jumps = {}, []
    for t, v in series.items():
        before, after = series.get(t-HALF), series.get(t+HALF)
        if before is not None and abs(v-before) > QC["jump"][variable]:
            jumps.append(t)
            out[t] = out[t-HALF] = "jump"
        if before is not None and after is not None and (v-before)*(v-after) > 0 and min(abs(v-before), abs(v-after)) > QC["spike"][variable]:
            out.setdefault(t, "spike")
    jumps.sort()
    for a, b in zip(jumps, jumps[1:]):
        if b-a <= timedelta(hours=QC["jump_pair_hours"]):
            out.update({t: "jump" for k in range((b-a)//HALF+1) if (t := a+k*HALF) in series})
    run = []
    for t in [*sorted(series), None]:
        if run and (t is None or t-run[-1] != HALF or series[t] != series[run[-1]]):
            if len(run) >= QC["stuck"][variable] and (variable == "32" or series[run[0]] < QC["stuck_humidity_below"]):
                for x in run:
                    out.setdefault(x, "stuck")
            run = []
        run.append(t)
    return out


def daily_means(series):
    days = defaultdict(list)
    for t, v in series.items():
        days[t.date()].append(v)
    return {d: statistics.fmean(v) for d, v in days.items() if len(v) >= QC["minimum_daily_readings"]}


def control(rows, neighbour, station):
    """Rows relabelled V when they are V or pass; the rest keep their label. Returns also the account."""
    mine, other = values(rows), values(neighbour)
    tests, untested = {}, set()
    for v in ("32", "33"):
        tests[v] = suspicious(mine[v], v)
        a, b, (low, high) = daily_means(mine[v]), daily_means(other[v]), QC["daily_difference"][station][v]
        far = {d for d in a if d in b and not low <= a[d]-b[d] <= high}
        untested |= {(v, t) for t in mine[v] if t.date() not in a or t.date() not in b}
        for t in mine[v]:
            if t.date() in far:
                tests[v].setdefault(t, "neighbour")
    out, account = [], Counter()
    for x in rows:
        t, label = datetime.fromisoformat(x["data_lectura"][:19]), x.get("codi_estat")
        x = {"codi_estat": None, "valor_lectura": None, **x}
        if label == "V":
            account["valid"] += 1
        else:
            why = tests[x["codi_variable"]].get(t)
            account["rejected_"+why if why else "accepted"] += 1
            if not why:
                account["accepted_without_neighbour"] += (x["codi_variable"], t) in untested
                x["codi_estat"] = "V"
        out.append(x)
    return out, dict(account)


def false_alarms(rows, neighbour, station):
    """Share of V readings the own control would have rejected: its known cost."""
    valid = [x for x in rows if x.get("codi_estat") == "V"]
    _, account = control([{**x, "codi_estat": None} for x in valid], neighbour, station)
    return {"valid_readings": len(valid), "would_reject": sum(n for k, n in account.items() if k.startswith("rejected"))}


def units_verified(raw):
    try:
        units = {str(x["codi_variable"]): x["unitat"] for x in json.loads(raw)}
        return units["32"] == "°C" and units["33"] == "%"
    except (ValueError, KeyError, TypeError):
        return False


def summarize(months, station, year):
    parts = {m: months.get((station, year, m)) for m in range(1, 13)}
    row = {"status": "UNKNOWN", "missing_months": [m for m, p in parts.items() if p is None],
           "empty_months": [m for m, p in parts.items() if p == []]}
    if row["missing_months"]:
        return row
    rows = [x for p in parts.values() for x in p]
    neighbour = [x for m in range(1, 13) for x in months.get((NEIGHBOUR, year, m)) or []]
    controlled, account = control(rows, neighbour, station)
    plain = [{"codi_estat": None, "valor_lectura": None, **x} for x in rows]
    return {**row, "status": "REDUCED", "readings": account, "false_alarms": false_alarms(rows, neighbour, station),
            "only_validated": base.reduce(plain, station, year), "with_own_control": base.reduce(controlled, station, year)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    out = p.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    raw = fetch(VARIABLES)
    verified = raw is not None and units_verified(raw)
    months, sources = capture(out) if verified else ({}, {})
    years = {f"{s}-{y}": summarize(months, s, y) for s in base.STATIONS for y in base.YEARS}
    report = {"schema": "nivo-xema-monthly/2", "units_verified": verified, "quality_control": QC, "sources": sources, "years": years,
              "attribution": "Meteocat, XEMA (Dades Obertes de Catalunya)", "operational": False,
              "limits": ["with_own_control is PROVISIONAL: Meteocat has not validated those readings and may still withdraw them.",
                         "The control finds jumps, spikes, stuck sensors and gross daily offsets, not small biases or slow drift.",
                         "Three calendar years, not a climate normal. Estimated pressure, no wind, no production claim."]}
    (out/"manifest.json").write_text(json.dumps(report, indent=1, allow_nan=False)+"\n", encoding="utf-8")
    for key, row in years.items():
        print(key, row["status"], "missing", row["missing_months"], json.dumps(row.get("readings")), json.dumps(row.get("false_alarms")),
              *(f"{k} {row[k]['coverage']:.4f}" for k in ("only_validated", "with_own_control") if k in row))
    print("FAILED", json.dumps({k: v for k, v in sources.items() if v["status"] != "CAPTURED"})[:3000])
    return int(any(r["status"] != "REDUCED" for r in years.values()))


if __name__ == "__main__":
    raise SystemExit(main())
