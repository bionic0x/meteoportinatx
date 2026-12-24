"""Offline, digest-pinned staging of privately restored #259 ZIPs. No provider or Drive calls."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

INDEX = Path(__file__).with_name("security259_archive_index.tsv")
MULTIPART_ID = 17304595845
MANIFEST_SHA = "d9686a69fac66427e6ae4c35e98eebe8ab8d7b42aa7153030e5e87d087c5ecfc"


@dataclass(frozen=True)
class Artifact:
    run: int | None
    artifact: int
    size: int
    sha: str

    @property
    def name(self):
        if self.run is None:
            return f"security-259-direct-{self.artifact}.zip"
        return f"security-259-run-{self.run}-artifact-{self.artifact}.zip"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load_index(path=INDEX):
    records = {}
    runs = set()
    for line in path.read_text(encoding="ascii").splitlines():
        if not line or line.startswith("#"):
            continue
        run, aid, size, digest = line.split()
        record = Artifact(None if run == "-" else int(run), int(aid), int(size), digest)
        require(record.artifact > 0 and record.size > 0 and
                re.fullmatch(r"[a-f0-9]{64}", digest), "invalid index entry")
        require(record.artifact not in records, "duplicate artifact")
        if record.run is not None:
            require(record.run > 0 and record.run not in runs, "duplicate run")
            runs.add(record.run)
        records[record.artifact] = record
    return records


def local_file(parent, name, size):
    require(Path(name).name == name, "unsafe filename")
    path = parent / name
    require(not path.is_symlink() and path.is_file() and
            path.resolve().parent == parent.resolve() and path.stat().st_size == size,
            "missing or unexpected archive object")
    return path


def copy_checked(path, target, size, digest, total):
    seen = 0
    check = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            seen += len(chunk)
            require(seen <= size, "archive length exceeded")
            check.update(chunk)
            total.update(chunk)
            target.write(chunk)
    require(seen == size and check.hexdigest() == digest, "archive size or SHA256 mismatch")


def stage(record, root, output, *, multipart=False, checkout=None):
    root, output = Path(root), Path(output)
    require(root.is_dir() and not root.is_symlink(), "invalid archive root")
    require(output.parent.is_dir() and not output.exists() and not output.is_symlink(),
            "output must be new in existing directory")
    if checkout is not None:
        checkout = Path(checkout).resolve()
        require(all(p.resolve() != checkout and checkout not in p.resolve().parents
                    for p in (root, output)), "private inputs/outputs must be outside checkout")
    total = hashlib.sha256()
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as target:
            tmp = Path(target.name)
            if multipart:
                require(record.artifact == MULTIPART_ID, "no pinned multipart manifest for artifact")
                folder = root / f"security-259-{record.artifact}-multipart"
                require(folder.is_dir() and not folder.is_symlink(), "missing multipart folder")
                manifest = folder / "manifest.json"
                require(manifest.is_file() and not manifest.is_symlink() and
                        manifest.stat().st_size <= 8192, "invalid manifest")
                raw = manifest.read_bytes()
                require(hashlib.sha256(raw).hexdigest() == MANIFEST_SHA, "manifest hash mismatch")
                m = json.loads(raw)
                require(m["source_artifact_id"] == record.artifact and
                        m["source_run_id"] == record.run and m["original_name"] == record.name and
                        m["original_bytes"] == record.size and m["original_sha256"] == record.sha and
                        len(m["parts"]) == 7, "manifest identity mismatch")
                for i, part in enumerate(m["parts"], 1):
                    name = f"{record.name}.part{i:03d}"
                    require(part["name"] == name and target.tell() == part["offset"],
                            "part order mismatch")
                    names = [n for n in (name, name + ".bin") if (folder / n).exists()]
                    require(len(names) == 1, "missing or ambiguous part")
                    path = local_file(folder, names[0], part["bytes"])
                    copy_checked(path, target, part["bytes"], part["sha256"], total)
            else:
                path = local_file(root, record.name, record.size)
                copy_checked(path, target, record.size, record.sha, total)
            require(target.tell() == record.size and total.hexdigest() == record.sha,
                    "complete archive identity mismatch")
            target.flush()
            os.fsync(target.fileno())
        with zipfile.ZipFile(tmp) as archive:
            require(archive.testzip() is None, "ZIP CRC mismatch")
            members = len(archive.infolist())
        # Publish only a verified file; link fails if another writer created output.
        os.link(tmp, output)
        return {"artifact_id": record.artifact, "run_id": record.run,
                "bytes": record.size, "sha256": record.sha, "zip_members": members,
                "state": "OFFLINE_RESTORE_PASS", "operational": False}
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--artifact", type=int)
    group.add_argument("--run", type=int)
    parser.add_argument("--archive-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--multipart", action="store_true")
    args = parser.parse_args()
    records = load_index()
    matches = [r for r in records.values()
               if (r.artifact == args.artifact if args.artifact is not None else r.run == args.run)]
    require(len(matches) == 1, "unknown or ambiguous artifact")
    print(json.dumps(stage(matches[0], args.archive_root, args.out, multipart=args.multipart,
                           checkout=Path(__file__).resolve().parents[1]), sort_keys=True))


if __name__ == "__main__":
    main()
