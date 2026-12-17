#!/usr/bin/env python3
"""Read-only replay of restored A1 snapshots; emits JSON to stdout."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ledger_a1_shadow_replay import replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training", type=Path, required=True)
    parser.add_argument("--evaluation", type=Path, required=True)
    parser.add_argument("--training-published-at", required=True,
                        help="Actual UTC publication time of independently verified training archive")
    args = parser.parse_args()
    train = json.loads(args.training.read_bytes())
    evaluation = json.loads(args.evaluation.read_bytes())
    print(json.dumps(replay(train, evaluation, args.training_published_at),
                     indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
