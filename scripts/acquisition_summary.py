"""Summarize append-only acquisition spans; unfinished is UNKNOWN, not zero."""
import json
import sys
from pathlib import Path


def summarize(path):
    if not path.is_file():
        return dict(state="UNKNOWN", reason="no_trace", spans=[])
    starts, ends, invalid = {}, {}, 0
    for line in path.read_text().splitlines():
        try:
            row = json.loads(line)
            if row["schema"] != "mountain-acquisition/1":
                raise ValueError("schema")
            target = starts if row["event"] == "START" else ends if row["event"] == "END" else None
            if target is None or row["id"] in target:
                raise ValueError("event")
            target[row["id"]] = row
        except (ValueError, KeyError, TypeError):
            invalid += 1
    rows = []
    for ident, start in starts.items():
        end = ends.get(ident)
        rows.append(dict(label=start["label"], budget_seconds=start["budget_seconds"],
                         state=end["state"] if end and end["label"] == start["label"] else "UNKNOWN_INTERRUPTED",
                         elapsed_seconds=end["elapsed_seconds"] if end and end["label"] == start["label"] else None))
    return dict(state="TRACED" if rows else "UNKNOWN", invalid_rows=invalid,
                unmatched_end=len(set(ends)-set(starts)), spans=rows)


if __name__ == "__main__":
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2))
