#!/usr/bin/env python3
"""Read staged public metadata only; separate model outcomes from HTTP attempts."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path

FIELDS = ("requested", "available", "rate_limited", "deferred")
KINDS = ("ensemble", "deterministic")


def summarize(core, extended):
    unavailable = {"schema": "meta-acquisition-audit/1", "state": "UNKNOWN",
                   "new_acquisition": False}
    try:
        issued = datetime.fromisoformat(extended["issued_utc"].replace("Z", "+00:00"))
        if issued.utcoffset() is None:
            return unavailable
        source = core["fuentes"]["meta_15d"]
        if not isinstance(source, str):
            return unavailable
        provenance = ("NEW" if source.startswith("ok · ") else
                      "CACHED" if source.startswith(("caché ", "API falló (")) else "UNKNOWN")
        scopes = {}
        for kind in KINDS:
            row = extended["acquisition"][kind]
            counts = {key: row[key] for key in FIELDS}
            if any(type(n) is not int or n < 0 for n in counts.values()):
                return unavailable
            if counts["available"] + counts["rate_limited"] + counts["deferred"] > counts["requested"]:
                return unavailable
            # Reconcile the aggregate against the actual per-model status rows.
            rows = [r for r in extended["sources"].values() if r.get("kind") == kind]
            if (len(rows) != counts["requested"]
                    or sum(r.get("state") == "OK" for r in rows) != counts["available"]
                    or sum(r.get("reason") == "RATE_LIMITED" and r.get("http_status") == 429 for r in rows) != counts["rate_limited"]
                    or sum(r.get("reason") == "QUOTA_BACKOFF" for r in rows) != counts["deferred"]):
                return unavailable
            # New producer counts are optional on historical snapshots.
            if "received" in row or "zero_support" in row:
                received, zero = row["received"], row["zero_support"]
                if (type(received) is not int or type(zero) is not int
                        or received != counts["available"] + zero
                        or received > counts["requested"]
                        or received != sum(r.get("transport_state") == "RECEIVED" for r in rows)
                        or zero != sum(r.get("reason") == "NO_VALID_POINT_DAYS" for r in rows)):
                    return unavailable
                counts.update(received=received, zero_support=zero)
            counts["other_unavailable"] = (counts["requested"] - counts["available"]
                                           - counts["rate_limited"] - counts["deferred"])
            scopes[kind] = counts
        return {"schema": "meta-acquisition-audit/1", "state": "MEASURED",
                "issued_utc": issued.astimezone(timezone.utc).isoformat(),
                "provenance": provenance, "new_acquisition": provenance == "NEW",
                "scope": "operational metaanalysis model outcomes, not HTTP attempt count",
                "scopes": scopes}
    except (AttributeError, KeyError, TypeError, ValueError):
        return unavailable


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("api", type=Path)
    args = parser.parse_args()
    try:
        core = json.loads((args.api / "core.json").read_text(encoding="utf-8"))
        extended = json.loads((args.api / "extended.json").read_text(encoding="utf-8"))
        result = summarize(core, extended)
    except (OSError, ValueError):
        result = summarize({}, {})
    message = json.dumps(result, sort_keys=True, ensure_ascii=True)
    print("::notice title=Operational metaanalysis acquisition::" + message)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        try:
            with open(summary, "a", encoding="utf-8") as out:
                out.write("\n### Metaanalysis acquisition outcomes (#256)\n\n")
                out.write("```json\n" + message + "\n```\n")
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
