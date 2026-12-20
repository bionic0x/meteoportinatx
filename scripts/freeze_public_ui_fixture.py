"""Freeze public packets for an offline populated browser audit. No provider calls."""
import argparse
import json
import sys
from pathlib import Path

from check_release_candidate import pages_get
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nowcast_shared import fresh, pages, read_json, sha

COAST = ("core", "radar", "series", "atmos", "sat", "mar", "modx", "forense")


def freeze(out):
    before = pages_get("SHA256SUMS.source.json")
    coastal = {p: pages_get(f"portinatx/api/{p}.json") for p in COAST}
    issued = read_json(coastal["core"]).get("issued")
    if not fresh(issued):
        raise ValueError("stale coastal core")
    for raw in coastal.values():
        read_json(raw)
    mountain = pages()
    if pages_get("portinatx/api/core.json") != coastal["core"] or pages_get("SHA256SUMS.source.json") != before:
        raise ValueError("publication changed during acquisition")
    info = {"schema": "meteo-populated-ui-fixture/1", "pages_commit": json.loads(before).get("commit"),
            "domains": {}, "note": "Mountain manifest verified; coastal core and source metadata bracketed, not a cryptographic cross-part manifest."}
    for domain, parts, stamp in (("portinatx", coastal, issued), ("pirineo", mountain.parts, mountain.issued)):
        folder = out / domain
        folder.mkdir(parents=True, exist_ok=True)
        for part, raw in parts.items():
            (folder / (part + ".json")).write_bytes(raw)
        info["domains"][domain] = {"issued": stamp, "parts": {p: sha(raw) for p, raw in parts.items()}}
    (out / "receipt.json").write_text(json.dumps(info, indent=2) + "\n")
    print(json.dumps(info))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    freeze(parser.parse_args().out)
