#!/usr/bin/env python3
"""Read-only replay of restored A1 snapshots; emits JSON to stdout."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from a1_mf_match_storage import read_matches  # noqa: E402
from ledger_a1_shadow_replay import replay  # noqa: E402

MAX_JSON = 8_000_000


def load_snapshot(path):
    """Read a plain snapshot, or reassemble a sharded one using its package index."""
    path = Path(path)
    snapshot = json.loads(path.read_bytes())
    if "pair_storage" not in snapshot:
        return snapshot
    indexes = list((path.parent / "indice").glob("*.json"))
    if path.name != "matches.json" or len(indexes) != 1:
        raise ValueError("sharded snapshot requires its complete restored package")
    return read_matches(path.parent, json.loads(indexes[0].read_bytes())["sha256"], MAX_JSON)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training", type=Path, required=True)
    parser.add_argument("--evaluation", type=Path, required=True)
    parser.add_argument("--training-published-at", required=True,
                        help="Actual UTC publication time of independently verified training archive")
    args = parser.parse_args()
    train = load_snapshot(args.training)
    evaluation = load_snapshot(args.evaluation)
    print(json.dumps(replay(train, evaluation, args.training_published_at),
                     indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
