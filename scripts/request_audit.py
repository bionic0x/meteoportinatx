"""Peticiones HTTP por host de los workflows que adquieren datos (#256, criterio 3).

summarize: suma el registro del job (scripts/audit/sitecustomize.py), lo escribe en el
           resumen del workflow y emite una anotación `::notice` legible por la API.
report:    lee esas anotaciones de las ejecuciones de los últimos N días y estima las
           peticiones por hora a un host (por defecto api.open-meteo.com).
Solo cuenta intentos (reintentos incluidos); no ve respuestas ni datos. Es una COTA
INFERIOR: solo ve `urllib` en procesos Python que cargan PYTHONPATH (no Node, ni el
`requests` interno de pip, ni hijos creados con fork, ni `python -I`).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

TITLE = "HTTP requests by host"
HOURLY_TITLE = "HTTP requests by actual UTC hour"
PHASE_TITLE = "NWP requests by UTC hour and phase"
PHASES = frozenset(("build-validation", "coastal", "mountain", "stage-site", "pirineo-v2", "regional-zones", "operator-declarations"))
NWP_HOSTS = frozenset(("api.open-meteo.com", "ensemble-api.open-meteo.com", "historical-forecast-api.open-meteo.com", "previous-runs-api.open-meteo.com", "single-runs-api.open-meteo.com"))
WORKFLOWS = ("deploy.yml", "nwp-capture.yml", "a1-ensemble-archive.yml", "nwp-station-archive.yml", "ax-experimental.yml", "alp-operate.yml")


def total(log: Path) -> Counter:
    counts = Counter()
    if log.is_file():
        for line in log.read_text(encoding="utf-8").splitlines():
            try:
                counts.update({str(k): int(v) for k, v in json.loads(line)["hosts"].items()})
            except (ValueError, KeyError, TypeError):
                continue
    return counts


def hourly(log: Path) -> dict:
    out = defaultdict(Counter)
    if log.is_file():
        for line in log.read_text(encoding="utf-8").splitlines():
            try:
                rows = json.loads(line).get("hours_utc", {})
                for hour, counts in rows.items():
                    datetime.strptime(hour, "%Y-%m-%dT%H")
                    out[hour].update({str(k): int(v) for k, v in counts.items() if type(v) is int and v >= 0})
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
    return dict(out)


def phase_hourly(log: Path) -> dict:
    """Observed counts per hour and reviewed phase; legacy rows unattributed."""
    result = defaultdict(lambda: defaultdict(Counter))
    if log.is_file():
        for line in log.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                phase = row.get("phase")
                if not isinstance(phase, str) or phase not in PHASES:
                    phase = "unattributed"
                for hour, counts in row.get("hours_utc", {}).items():
                    datetime.strptime(hour, "%Y-%m-%dT%H")
                    if not isinstance(counts, dict):
                        continue
                    filtered = {h: n for h, n in counts.items()
                                if h in NWP_HOSTS and type(n) is int and n >= 0}
                    if filtered:
                        result[hour][phase].update(filtered)
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
    return {hour: dict(phases) for hour, phases in result.items()}


def notice(counts: Counter) -> str:
    body = "; ".join(f"{h}={n}" for h, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
    return f"::notice title={TITLE}::{body or 'none'}"


def parse_notice(message: str) -> Counter:
    out = Counter()
    for part in (message or "").split(";"):
        host, sep, n = part.strip().rpartition("=")
        if sep and host and n.isdigit():
            out[host] += int(n)
    return out


def summarize(log: Path) -> int:
    counts = total(log)
    print(notice(counts), flush=True)
    for hour, bucket in sorted(hourly(log).items()):
        print(f"::notice title={HOURLY_TITLE}::{hour}Z " + notice(bucket).split("::", 2)[2], flush=True)
    for hour, phases in sorted(phase_hourly(log).items()):
        for phase, bucket in sorted(phases.items()):
            print(f"::notice title={PHASE_TITLE}::{hour}Z {phase} " + notice(bucket).split("::", 2)[2], flush=True)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        rows = "".join(f"| {h} | {n} |\n" for h, n in sorted(counts.items(), key=lambda kv: -kv[1]))
        with open(path, "a", encoding="utf-8") as f:
            f.write("### Peticiones HTTP por host (intentos, reintentos incluidos)\n\n| Host | Peticiones |\n|---|---|\n"
                    + (rows or "| (ninguna) | 0 |\n"))
    return 0


class ApiError(RuntimeError):
    """La API de GitHub no respondió tras los reintentos."""


def _api(path: str, *, attempts: int = 4, sleep=time.sleep):
    """GET con reintentos: un informe de 7 días hace cientos de llamadas y un fallo
    transitorio (red, proxy, límite secundario) no debe tirar todo el cálculo."""
    last = ""
    for attempt in range(attempts):
        res = subprocess.run(["gh", "api", path], capture_output=True, text=True)
        if res.returncode == 0:
            try:
                return json.loads(res.stdout)
            except ValueError:
                last = "respuesta no JSON"
        else:
            last = (res.stderr or res.stdout or "error").strip().splitlines()[-1][:160] if (res.stderr or res.stdout) else "error"
        if attempt < attempts - 1:
            sleep(2 * 2 ** attempt)
    raise ApiError(f"{path.split('?')[0]}: {last}")


def report(repo: str, days: int, host: str, *, api=_api, now=None) -> dict:
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    per_hour, exact_hours, runs, measured, exact_jobs = defaultdict(int), defaultdict(int), 0, 0, 0
    errors = []

    def get(path, default):
        try:
            return api(path)
        except ApiError as exc:       # UNKNOWN no es cero: se cuenta y se declara en el informe
            errors.append(str(exc))
            return default

    for wf in WORKFLOWS:
        page = 1
        while True:
            data = get(f"repos/{repo}/actions/workflows/{wf}/runs?per_page=100&page={page}&created=>={since:%Y-%m-%d}", {})
            items = data.get("workflow_runs", [])
            for run in items:
                runs += 1
                jobs = get(f"repos/{repo}/actions/runs/{run['id']}/jobs?per_page=100", {}).get("jobs", [])
                for job in jobs:
                    annotations = get(f"repos/{repo}/check-runs/{job['id']}/annotations?per_page=100", [])
                    buckets = {}
                    for ann in annotations:
                        if ann.get("title") != HOURLY_TITLE:
                            continue
                        stamp, sep, body = ann.get("message", "").partition(" ")
                        try:
                            dt = datetime.strptime(stamp, "%Y-%m-%dT%HZ").replace(tzinfo=timezone.utc)
                        except ValueError:
                            continue
                        if sep and dt + timedelta(hours=1) > since and dt <= now:
                            buckets[stamp[:-1]] = parse_notice(body).get(host, 0)
                    if buckets:
                        exact_jobs += 1
                        for hour, n in buckets.items():
                            exact_hours[hour] += n
                    # Legacy report remains an estimate by job start, not actual hourly use.
                    for ann in annotations:
                        if ann.get("title") == TITLE:
                            measured += 1
                            hour = (job.get("started_at") or run["created_at"])[:13]
                            per_hour[hour] += parse_notice(ann.get("message", "")).get(host, 0)
            if len(items) < 100:
                break
            page += 1
    values = sorted(per_hour.values())
    return {"host": host, "days": days, "runs": runs, "jobs_measured": measured,
            "api_errors": len(errors), "complete": not errors, "api_error_samples": errors[:3],
            "hours_with_requests": len(values), "total": sum(values),
            "max_per_hour": values[-1] if values else 0,
            "p95_per_hour": values[min(len(values) - 1, int(0.95 * len(values)))] if values else 0,
            "busiest_hours": sorted(per_hour.items(), key=lambda kv: -kv[1])[:5],
            "legacy_hour_semantics": "job_start_estimate",
            "observed_utc_hour": {"jobs_with_hourly_annotations": exact_jobs,
                                  "total": sum(exact_hours.values()),
                                  "max_per_hour": max(exact_hours.values(), default=0),
                                  "busiest_hours": sorted(exact_hours.items(), key=lambda kv: -kv[1])[:5],
                                  "scope": "instrumented urllib attempts only; partial coverage"}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("summarize")
    s.add_argument("--log", type=Path, default=Path(os.environ.get("METEO_REQUEST_LOG", "requests.jsonl")))
    local = sub.add_parser("local")
    local.add_argument("--log", type=Path, default=Path(os.environ.get("METEO_REQUEST_LOG", "requests.jsonl")))
    r = sub.add_parser("report")
    r.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "bionic0x/meteoportinatx"))
    r.add_argument("--days", type=int, default=7)
    r.add_argument("--host", default="api.open-meteo.com")
    a = ap.parse_args(argv)
    if a.cmd == "summarize":
        return summarize(a.log)
    if a.cmd == "local":
        if not a.log.is_file():
            print(json.dumps({"state": "UNKNOWN", "reason": "audit_file_missing"}))
            return 1
        buckets = hourly(a.log)
        counts = total(a.log)
        print(json.dumps({"state": "MEASURED" if buckets else "UNKNOWN",
                          "scope": "instrumented urllib attempts only",
                          "hosts": dict(counts), "hours_utc": buckets,
                          "nwp_by_phase_utc": phase_hourly(a.log)}, indent=2))
        return 0
    print(json.dumps(report(a.repo, a.days, a.host), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
