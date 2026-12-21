"""Bounded public-site handoff. No acquisition, no cross-run stale fallback."""
import argparse
import hashlib
import io
import json
import re
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

MAX_FILES = 20000
MAX_BYTES = 512 * 1024**2
MANIFEST = "_pages_handoff.json"
REQUIRED = (
    "index.html", "portinatx/api/core.json", "pirineo/api/core.json",
    "pirineo/api/extended.json", "SHA256SUMS.txt", "SHA256SUMS.source.json",
)
DENIED = {"config.env", "state.json", ".git", ".ssh", "credentials.json"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024**2), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_name(name):
    p = PurePosixPath(name)
    require(not p.is_absolute() and p.as_posix() == name and
            all(x not in ("", ".", "..") and x not in DENIED and
                not x.startswith(".env") for x in p.parts) and
            not any(c in name for c in ("\\", "\x00", "\n", "\r")) and
            p.suffix.lower() not in (".pem", ".key", ".jsonl"),
            "unsafe public path")
    return p


def check_identity(commit, run_id):
    require(re.fullmatch(r"[a-f0-9]{40}", commit) is not None and
            re.fullmatch(r"[0-9]{1,20}", run_id) is not None,
            "invalid build identity")


def check_site(root, commit, now):
    for name in REQUIRED:
        require((root / name).is_file(), "missing required public file")
    meta = json.loads((root / "SHA256SUMS.source.json").read_text())
    require(meta.get("commit") == commit, "source commit mismatch")
    for domain in ("portinatx", "pirineo"):
        obj = json.loads((root / domain / "api/core.json").read_text())
        dt = datetime.fromisoformat(obj["issued"].replace("Z", "+00:00"))
        require(dt.tzinfo is not None, "naive observation time")
        age = (now - dt.astimezone(timezone.utc)).total_seconds()
        require(-360 <= age <= 4 * 3600, "expired or future public snapshot")
        if domain == "portinatx":
            gov = obj.get("governance") or {}
            require(not any(gov.get(k) for k in ("dissent", "anomalies", "overrides")) and
                    not any(c.get("source_root") == "owner" or c.get("label") == "OWNER"
                            for c in gov.get("claims", [])), "private owner evidence")
            require(any(s.get("status") == "ok" for s in obj.get("sources", [])),
                    "no usable coastal source")
        else:
            require(bool(obj.get("puntos")), "no mountain points")


def inventory(root):
    require(root.is_dir() and not root.is_symlink(), "invalid public tree")
    rows = {}
    total = 0
    for p in sorted(root.rglob("*")):
        name = p.relative_to(root).as_posix()
        safe_name(name)
        require(not p.is_symlink(), "symlink in public tree")
        if p.is_dir():
            continue
        require(p.is_file() and name != MANIFEST, "non-regular public file")
        size = p.stat().st_size
        total += size
        require(total <= MAX_BYTES and len(rows) < MAX_FILES, "public inventory cap")
        rows[name] = {"bytes": size, "sha256": file_sha(p)}
    return rows


def seal(root, bundle, commit, run_id, now):
    check_identity(commit, run_id)
    rows = inventory(root)
    check_site(root, commit, now)
    manifest = json.dumps(dict(schema="pages-handoff/1", commit=commit, run_id=run_id,
                               files=rows), sort_keys=True, separators=(",", ":")).encode()
    require(len(manifest) <= 8 * 1024**2, "manifest cap")
    with tarfile.open(bundle, "x:gz") as tar:
        for name in rows:
            tar.add(root / name, arcname=name, recursive=False)
        info = tarfile.TarInfo(MANIFEST)
        info.size = len(manifest)
        tar.addfile(info, io.BytesIO(manifest))
    return file_sha(bundle)


def restore(root, bundle, commit, run_id, digest, now):
    check_identity(commit, run_id)
    require(not root.exists(), "existing site preserved")
    require(bundle.is_file() and not bundle.is_symlink() and
            bundle.stat().st_size <= MAX_BYTES + 16 * 1024**2 and
            re.fullmatch(r"[a-f0-9]{64}", digest) and file_sha(bundle) == digest,
            "handoff digest mismatch")
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".public-handoff-", dir=root.parent) as tmp:
        stage = Path(tmp) / "site"
        stage.mkdir()
        seen = set()
        total = 0
        with tarfile.open(bundle, "r:gz") as tar:
            for member in tar:
                name = member.name
                safe_name(name)
                require(member.isfile() and name not in seen and
                        len(seen) <= MAX_FILES, "unsafe or duplicate archive member")
                seen.add(name)
                total += member.size
                require(member.size >= 0 and total <= MAX_BYTES + 8 * 1024**2,
                        "archive expansion cap")
                if name == MANIFEST:
                    require(member.size <= 8 * 1024**2, "manifest cap")
                dest = stage / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as source, dest.open("xb") as target:
                    remaining = member.size
                    while remaining:
                        chunk = source.read(min(1024**2, remaining))
                        require(bool(chunk), "truncated archive")
                        target.write(chunk)
                        remaining -= len(chunk)
        manifest_path = stage / MANIFEST
        manifest = json.loads(manifest_path.read_text())
        manifest_path.unlink()
        require(set(manifest) == {"schema", "commit", "run_id", "files"} and
                manifest["schema"] == "pages-handoff/1" and
                manifest["commit"] == commit and manifest["run_id"] == run_id,
                "handoff identity mismatch")
        require(inventory(stage) == manifest["files"], "public file inventory mismatch")
        check_site(stage, commit, now)
        require(not root.exists(), "existing site preserved")
        stage.rename(root)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("seal", "restore"))
    p.add_argument("--site", type=Path, required=True)
    p.add_argument("--bundle", type=Path, required=True)
    p.add_argument("--commit", required=True)
    p.add_argument("--run-id", required=True)
    p.add_argument("--digest")
    a = p.parse_args()
    now = datetime.now(timezone.utc)
    if a.mode == "seal":
        print(seal(a.site, a.bundle, a.commit, a.run_id, now))
    else:
        restore(a.site, a.bundle, a.commit, a.run_id, a.digest or "", now)
        print("PUBLIC_HANDOFF_VERIFIED")


if __name__ == "__main__":
    main()
