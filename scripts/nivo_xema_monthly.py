"""XEMA 2023-2025 by calendar month: the yearly query of nivo_observed_sources times out.

Same stations, filters, quality rules and denominators; public access without credentials. Each
month is requested once. A year is reduced only when its twelve months were captured.
"""
import argparse
import json
from pathlib import Path
from urllib.parse import urlencode

import nivo_observed_sources as base

LIMIT = 4000          # 31 days x 48 half-hours x 2 variables = 2976
MAX_FAILURES = 3      # consecutive: stop asking an unavailable service


def month_url(station, year, month):
    end = f"{year+month//12}-{month % 12+1:02d}"
    where = (f"codi_estacio='{station}' AND codi_variable in ('32','33') AND codi_base='SH' "
             f"AND data_lectura >= '{year}-{month:02d}-01T00:00:00' AND data_lectura < '{end}-01T00:00:00'")
    return base.XEMA+"?"+urlencode({"$select": "codi_estacio,codi_variable,data_lectura,valor_lectura,codi_estat,codi_base",
                                    "$where": where, "$order": "data_lectura,codi_variable", "$limit": LIMIT})


def capture(out, acquire=base.acquire):
    out.mkdir(parents=True, exist_ok=False)
    sources, years, failures = {}, {}, 0
    for station in base.STATIONS:
        for year in base.YEARS:
            rows, missing = [], []
            for month in range(1, 13):
                name = f"xema-{station}-{year}-{month:02d}.json"
                if failures >= MAX_FAILURES:
                    sources[name] = {"status": "NOT_REQUESTED_AFTER_FAILURES"}
                    missing.append(month)
                    continue
                raw = acquire(month_url(station, year, month), out, sources, name)
                failures = failures+1 if raw is None else 0
                try:
                    part = json.loads(raw) if raw is not None else None
                    if not isinstance(part, list) or not part or len(part) >= LIMIT:
                        raise ValueError("empty, truncated or not a list")
                    if any(not x["data_lectura"].startswith(f"{year}-{month:02d}-") for x in part):
                        raise ValueError("month support")
                    rows += part
                except (ValueError, KeyError, TypeError) as exc:
                    sources[name]["month_error"] = str(exc)[:160]
                    missing.append(month)
            row = {"status": "UNKNOWN", "missing_months": missing}
            if not missing:
                try:
                    row = {"status": "REDUCED", "missing_months": [], "reduction": base.reduce(rows, station, year)}
                except (ValueError, KeyError, TypeError) as exc:
                    row["reason"] = str(exc)[:160]
            years[f"{station}-{year}"] = row
    report = {"schema": "nivo-xema-monthly/1", "sources": sources, "years": years, "operational": False,
              "limits": "Three calendar years, not a climate normal. Estimated pressure, no wind, no production claim. A missing month leaves its year UNKNOWN."}
    (out/"manifest.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    report = capture(p.parse_args().out)
    for key, row in report["years"].items():
        q = row.get("reduction", {})
        print(key, row["status"], "missing", row["missing_months"], "coverage", q.get("coverage"),
              "records", q.get("native_records"), "rejections", q.get("rejections"), row.get("reason", ""))
    bad = {k: v for k, v in report["sources"].items() if v["status"] != "RAW_CAPTURED" or "month_error" in v}
    print("FAILED", json.dumps(bad)[:4000])
    return int(any(r["status"] != "REDUCED" for r in report["years"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
