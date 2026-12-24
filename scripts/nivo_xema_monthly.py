"""XEMA 2023-2025 by calendar month: most yearly queries of nivo_observed_sources time out.

Same stations, filters, unit check, quality rules and denominators; public access without
credentials. A month that fails gets one second attempt after the first pass, never more. A year is
reduced only when its twelve months were answered; an answered but empty month is absence of data.
"""
import argparse
import json
import time
from pathlib import Path
from urllib.parse import urlencode

import nivo_observed_sources as base

LIMIT = 4000          # 31 days x 48 half-hours x 2 variables = 2976
MAX_FAILURES = 3      # consecutive: stop asking an unavailable service
BUDGET_SECONDS = 2100
VARIABLES = "https://analisi.transparenciacatalunya.cat/resource/4fb2-n3yi.json?"+urlencode({"$limit": 5000})


def month_url(station, year, month):
    end = f"{year+month//12}-{month % 12+1:02d}"
    where = (f"codi_estacio='{station}' AND codi_variable in ('32','33') AND codi_base='SH' "
             f"AND data_lectura >= '{year}-{month:02d}-01T00:00:00' AND data_lectura < '{end}-01T00:00:00'")
    return base.XEMA+"?"+urlencode({"$select": "codi_estacio,codi_variable,data_lectura,valor_lectura,codi_estat,codi_base",
                                    "$where": where, "$limit": LIMIT})


def units_verified(raw):
    try:
        units = {str(x["codi_variable"]): x["unitat"] for x in json.loads(raw)}
        return units["32"] == "°C" and units["33"] == "%"
    except (ValueError, KeyError, TypeError):
        return False


def parse_month(raw, year, month):
    part = json.loads(raw)
    if not isinstance(part, list) or len(part) >= LIMIT:
        raise ValueError("truncated or not a list")
    for x in part:
        if not isinstance(x, dict) or not str(x.get("data_lectura")).startswith(f"{year}-{month:02d}-"):
            raise ValueError("month support")
    return part


def summarize(rows, station, year):
    """The provider omits null fields. A reading without validation status is not V: rejected, never assumed."""
    unstated = sum("codi_estat" not in x for x in rows)
    rows = [{"codi_estat": None, "valor_lectura": None, **x} for x in rows]
    return {"readings_without_status": unstated, "reduction": base.reduce(rows, station, year)}


def capture(out, acquire=base.acquire, clock=time.monotonic):
    out.mkdir(parents=True, exist_ok=False)
    began, sources, months, years, failures = clock(), {}, {}, {}, 0
    report = {"schema": "nivo-xema-monthly/1", "units_verified": False, "sources": sources, "years": years,
              "operational": False,
              "limits": "Three calendar years, not a climate normal. Estimated pressure, no wind, no production claim. A missing month leaves its year UNKNOWN."}

    def save():
        (out/"manifest.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    raw = acquire(VARIABLES, out, sources, "xema-variables.json")
    report["units_verified"] = raw is not None and units_verified(raw)
    wanted = [(s, y, m) for y in base.YEARS for m in range(1, 13) for s in base.STATIONS]
    for attempt in (1, 2):
        for key in [k for k in wanted if k not in months]:
            station, year, month = key
            name = f"xema-{station}-{year}-{month:02d}.json"
            if failures >= MAX_FAILURES or clock()-began > BUDGET_SECONDS:
                sources.setdefault(name, {"status": "NOT_REQUESTED"})
                continue
            if attempt == 2 and sources[name]["status"] == "RAW_CAPTURED":
                continue  # answered but invalid: asking again would not be a transport retry
            raw = acquire(month_url(station, year, month), out, sources, name)
            sources[name]["attempt"] = attempt
            failures = failures+1 if raw is None else 0
            if raw is not None:
                try:
                    months[key] = parse_month(raw, year, month)
                except ValueError as exc:
                    sources[name]["month_error"] = str(exc)[:160]
            save()
    for station in base.STATIONS:
        for year in base.YEARS:
            parts = {m: months.get((station, year, m)) for m in range(1, 13)}
            row = {"status": "UNKNOWN", "missing_months": [m for m, p in parts.items() if p is None],
                   "empty_months": [m for m, p in parts.items() if p == []]}
            if not report["units_verified"]:
                row["reason"] = "metadata units unverified"
            elif not row["missing_months"]:
                try:
                    row.update(summarize([x for p in parts.values() for x in p], station, year), status="REDUCED")
                except (ValueError, KeyError, TypeError) as exc:
                    row["reason"] = f"{type(exc).__name__}: {exc}"[:160]
            years[f"{station}-{year}"] = row
    save()
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    report = capture(p.parse_args().out)
    for key, row in report["years"].items():
        q = row.get("reduction", {})
        print(key, row["status"], "missing", row["missing_months"], "empty", row["empty_months"],
              "without_status", row.get("readings_without_status"), "coverage", q.get("coverage"),
              "records", q.get("native_records"), "rejections", q.get("rejections"), row.get("reason", ""))
    bad = {k: v for k, v in report["sources"].items() if v["status"] != "RAW_CAPTURED" or "month_error" in v}
    print("FAILED", json.dumps(bad)[:4000])
    return int(any(r["status"] != "REDUCED" for r in report["years"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
