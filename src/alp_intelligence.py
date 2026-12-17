#!/usr/bin/env python3
"""Experimental ski operations metrics. No weather-derived opening declarations."""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

SCHEMA = "alp-operations/1"


def number(value, name, minimum=0):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value < minimum):
        raise ValueError(f"{name}: finite number >= {minimum} required")
    return value


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timezone required")
    return dt


def source_valid(source):
    return (isinstance(source, dict) and source.get("class") == "A"
            and isinstance(source.get("url"), str) and source["url"].startswith("https://")
            and isinstance(source.get("observed_at"), str))


def state(item, as_of, max_age_hours):
    """Only dated official operator records can establish actual open/closed state."""
    source = item.get("source")
    if not source_valid(source):
        return "unknown"
    try:
        age = (as_of - timestamp(source["observed_at"])).total_seconds() / 3600
    except (ValueError, TypeError):
        return "unknown"
    if not 0 <= age <= max_age_hours:
        return "unknown"
    status = item.get("state")
    return status if status in ("open", "closed") else "unknown"


def connectivity(graph, as_of, max_age_hours=6):
    """Directed graph; lower/upper reachability on the supplied inventory only.

    Unknown edges may be open in the upper envelope; closed edges never are.
    A piste may have several directed edges but its length is counted once.
    No inference from graph reachability is an operator opening announcement.
    """
    as_of = timestamp(as_of) if isinstance(as_of, str) else as_of
    if as_of.tzinfo is None:
        raise ValueError("timezone required")
    number(max_age_hours, "max_age_hours")
    nodes = graph["nodes"]
    if not isinstance(nodes, list) or not all(isinstance(n, str) and n for n in nodes):
        raise ValueError("invalid nodes")
    node_set = set(nodes)
    if len(node_set) != len(nodes):
        raise ValueError("duplicate nodes")
    if not nodes:
        raise ValueError("empty graph")
    starts = graph["access"]
    if not isinstance(starts, dict) or not starts or any(n not in node_set for n in starts.values()):
        raise ValueError("invalid access nodes")
    pistes = graph["pistes"]
    for pid, piste in pistes.items():
        if piste.get("km") is not None:
            number(piste["km"], pid)
    edges = graph["edges"]
    ids = set()
    adjacency = defaultdict(list)
    for edge in edges:
        eid = edge["id"]
        if not isinstance(eid, str) or not eid or eid in ids:
            raise ValueError("duplicate/invalid edge id")
        ids.add(eid)
        if edge["from"] not in node_set or edge["to"] not in node_set:
            raise ValueError("unknown edge endpoint")
        if edge["kind"] not in ("piste", "lift", "transfer"):
            raise ValueError("invalid edge kind")
        if edge["kind"] == "piste" and edge.get("piste_id") not in pistes:
            raise ValueError("unknown piste")
        adjacency[edge["from"]].append((edge, state(edge, as_of, max_age_hours)))

    def traverse(start, allowed):
        reached, skied = {start}, set()
        queue = deque([start])
        while queue:
            for edge, status in adjacency[queue.popleft()]:
                if status not in allowed:
                    continue
                if edge["kind"] == "piste":
                    skied.add(edge["piste_id"])
                dest = edge["to"]
                if dest not in reached:
                    reached.add(dest)
                    queue.append(dest)
        lengths = [pistes[p].get("km") for p in skied]
        return {"nodes": sorted(reached), "piste_ids": sorted(skied),
                "km": None if any(v is None for v in lengths) else round(sum(lengths), 4)}

    result = {}
    for name, start in starts.items():
        lower = traverse(start, {"open"})
        upper = traverse(start, {"open", "unknown"})
        result[name] = {"confirmed": lower, "possible": upper,
                        "other_access_confirmed": sorted(k for k, n in starts.items()
                                                         if k != name and n in lower["nodes"]),
                        "other_access_possible": sorted(k for k, n in starts.items()
                                                        if k != name and n in upper["nodes"])}
    return {"schema": SCHEMA, "as_of": as_of.isoformat(), "scope": "supplied_graph_only",
            "inventory_complete": False, "access": result,
            "unknown_edges": sum(status == "unknown" for pairs in adjacency.values() for _, status in pairs),
            "warning": "Not a live resort report or a guarantee of safe return."}


def availability(rows, start, end, total_km):
    """Calendar coverage; missing days are not closed days. No interpolation."""
    start, end = date.fromisoformat(start), date.fromisoformat(end)
    days = (end - start).days + 1
    if not 1 <= days <= 400:
        raise ValueError("invalid season interval")
    number(total_km, "total_km", 0.000001)
    seen, valid = set(), []
    for row in rows:
        day = date.fromisoformat(row["date"])
        if day in seen or not start <= day <= end:
            raise ValueError("duplicate/out-of-range daily record")
        seen.add(day)
        value = row.get("km_open")
        if value is None or not source_valid(row.get("source")):
            continue
        try:
            timestamp(row["source"]["observed_at"])
        except (ValueError, TypeError):
            continue
        number(value, "km_open")
        if value > total_km:
            raise ValueError("km_open exceeds denominator")
        valid.append(value)
    missing = days - len(valid)
    return {"calendar_days": days, "observed_days": len(valid), "missing_days": missing,
            "coverage_fraction": len(valid) / days,
            "open_days_observed": sum(v > 0 for v in valid),
            "days_ge_50pct_observed": sum(v >= .5 * total_km for v in valid),
            "days_ge_80pct_observed": sum(v >= .8 * total_km for v in valid),
            "km_days_observed": round(sum(valid), 4),
            "km_days_upper_bound": round(sum(valid) + missing * total_km, 4),
            "season_km_days": round(sum(valid), 4) if not missing else None,
            "denominator_km": total_km}


def economics(*, days, day_eur, pass_eur, transport_eur=0, extras_eur=0):
    """User-specified prices only; no automatic recommendation or tariff claim."""
    if type(days) is not int or days < 1:
        raise ValueError("days must be a positive integer")
    vals = [Decimal(str(number(x, n))) for x, n in
            ((day_eur, "day_eur"), (pass_eur, "pass_eur"),
             (transport_eur, "transport_eur"), (extras_eur, "extras_eur"))]
    daily, season, transport, extras = vals
    if not daily:
        raise ValueError("daily tariff must be positive")
    common = transport + extras
    total_day, total_pass = daily * days + common, season + common
    return {"assumption": "constant daily price; same total transport and extras",
            "days": days, "break_even_days": math.ceil(season / daily),
            "daily_total_eur": float(total_day), "pass_total_eur": float(total_pass),
            "pass_savings_eur": float(total_day - total_pass),
            "pass_cost_per_day_eur": float(round(total_pass / days, 2))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("connectivity", "availability", "economics"):
        cmd = sub.add_parser(name)
        cmd.add_argument("input", type=Path)
    args = parser.parse_args(argv)
    data = json.loads(args.input.read_text(encoding="utf-8"))
    if args.command == "connectivity":
        result = connectivity(**data)
    elif args.command == "availability":
        result = availability(**data)
    else:
        result = economics(**data)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
