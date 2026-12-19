"""Private solar input consumer: verify and materialize an immutable regional original."""
import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import zipfile

from archive_store import GDriveStore
from regional_grid_archive_originals import checked_existing, verify

ARTIFACT = 17311445270
NODES = {"42.5,1.5": "42.5-1.5.json", "42.5,2.0": "42.5-2.0.json"}
TILE = re.compile(r"dem/10/[0-9]+/[0-9]+\.png")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def validate(raw, root):
    verify(ARTIFACT, raw)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if set(archive.namelist()) != {"manifest.json", *NODES.values()}:
            raise ValueError("unexpected solar archive inventory")
        files = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(files["manifest.json"])
    if (manifest.get("experimental") is not True
            or manifest.get("period") != ["2026-12-20T00:00:00+00:00", "2026-12-23T00:00:00+00:00"]
            or set(manifest["nodes"]) != set(NODES)):
        raise ValueError("solar source identity differs")
    for key, name in NODES.items():
        node = manifest["nodes"][key]
        if node["file"] != name or sha(files[name]) != node["sha256"]:
            raise ValueError("inner weather digest differs")
        payload = json.loads(files[name])
        loc = [payload[k] for k in ("latitude", "longitude", "elevation")]
        if (loc != node["location"] or not all(type(v) in (float, int) and math.isfinite(v) for v in loc)
                or loc[:2] != [float(v) for v in key.split(",")]):
            raise ValueError("inner weather location differs")
    tiles = manifest["terrain_tile_sha256"]
    if len(tiles) != 8:
        raise ValueError("unexpected terrain inventory")
    for name, digest in tiles.items():
        if not TILE.fullmatch(name) or sha((root / name).read_bytes()) != digest:
            raise ValueError("terrain digest differs")
    return files, {"artifact_id": ARTIFACT, "original_sha256": sha(raw),
                   "original_bytes": len(raw), "manifest_sha256": sha(files["manifest.json"]),
                   "weather_nodes_verified": len(NODES), "terrain_tiles_verified": len(tiles),
                   "native_states": {key: manifest["nodes"][key]["state"] for key in NODES},
                   "period": manifest["period"], "operational": False,
                   "scientific_replay_executed": False, "source": "private_drive_archive"}


def materialize(store, root, target):
    raw = checked_existing(store, ARTIFACT)
    if raw is None:
        raise FileNotFoundError("missing private solar original")
    files, receipt = validate(raw, root)
    target.mkdir(parents=False, exist_ok=False)
    for name, data in files.items():
        with (target / name).open("xb") as f:
            f.write(data)
    return receipt


def terrain_root():
    # Manifest tile names are relative to the terrain producer's data root.
    return Path(__file__).resolve().parents[1] / "lab/terrain/data"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if (os.environ.get("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") not in ("push", "workflow_dispatch")):
        raise PermissionError("trusted main only")
    receipt = materialize(GDriveStore(), terrain_root(), args.out)
    print(json.dumps(receipt, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
