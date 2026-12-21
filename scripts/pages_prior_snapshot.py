"""Recover only a fresh, exact-commit verified public handoff from a prior run."""
import argparse
import json
import re
import subprocess
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pages_handoff as handoff

REPO = "bionic0x/meteoportinatx"
PATH = ".github/workflows/deploy.yml"
EVENTS = {"push", "schedule", "workflow_dispatch"}
MAX_ZIP = handoff.MAX_BYTES + 32 * 1024**2
PROVENANCE = "publication-reuse.json"


def utc(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    handoff.require(dt.tzinfo is not None, "UTC timestamp required")
    return dt.astimezone(timezone.utc)


def api(path):
    # gh uses the job's read-only token; do not print stderr, URLs or response bodies.
    result = subprocess.run(["gh", "api", path], capture_output=True, timeout=30, check=False)
    handoff.require(result.returncode == 0 and len(result.stdout) <= 8 * 1024**2,
                    "GitHub metadata unavailable")
    return json.loads(result.stdout)


def candidate(runs, commit, current, now, getter=api):
    """Select a single verified origin; no retries, no search beyond ten runs."""
    for run in runs[:10]:
        try:
            rid = str(run["id"])
            attempt = run["run_attempt"]
            age = (now - utc(run["created_at"])).total_seconds()
            valid = (re.fullmatch(r"[0-9]{1,20}", rid) and rid != current and
                     int(rid) < int(current) and type(attempt) is int and attempt > 0 and
                     run["head_sha"] == commit and run["head_branch"] == "main" and
                     run["event"] in EVENTS and run["status"] == "completed" and
                     run["conclusion"] in ("success", "failure") and
                     run["path"].split("@", 1)[0] == PATH and
                     run["head_repository"]["full_name"] == REPO and
                     run["repository"]["full_name"] == REPO and 0 <= age <= 4*3600)
            if not valid:
                continue
            jobs = getter(f"repos/{REPO}/actions/runs/{rid}/attempts/{attempt}/jobs?per_page=100")["jobs"]
            stage = [j for j in jobs if j["name"] == "stage-public-snapshot"]
            if len(stage) != 1 or stage[0]["conclusion"] != "success":
                continue
            artifacts = getter(f"repos/{REPO}/actions/runs/{rid}/artifacts?per_page=100")["artifacts"]
            name = f"verified-public-site-{rid}-{attempt}"
            matches = [a for a in artifacts if a["name"] == name]
            if len(matches) != 1:
                continue
            a = matches[0]
            aid = str(a["id"])
            size = a["size_in_bytes"]
            digest = a["digest"]
            identity = a["workflow_run"]
            if (not re.fullmatch(r"[0-9]{1,20}", aid) or a["expired"] is not False or
                    type(size) is not int or not 0 < size <= MAX_ZIP or
                    not re.fullmatch(r"sha256:[a-f0-9]{64}", digest) or
                    str(identity["id"]) != rid or identity["head_sha"] != commit):
                continue
            return dict(run_id=rid, attempt=attempt, artifact_id=aid, size=size,
                        digest=digest.split(":",1)[1])
        except (KeyError, TypeError, ValueError):
            continue
    raise ValueError("no eligible prior public snapshot")


def download(row, dest):
    path = f"repos/{REPO}/actions/artifacts/{row['artifact_id']}/zip"
    with dest.open("xb") as target:
        result = subprocess.run(["gh", "api", path], stdout=target,
                                stderr=subprocess.DEVNULL, timeout=120, check=False)
    handoff.require(result.returncode == 0, "artifact download unavailable")
    handoff.require(dest.stat().st_size == row["size"] and
                    handoff.file_sha(dest) == row["digest"], "artifact ZIP identity mismatch")


def unpack(zpath, bundle, row):
    handoff.require(zpath.stat().st_size == row["size"] and
                    handoff.file_sha(zpath) == row["digest"], "artifact ZIP digest mismatch")
    with zipfile.ZipFile(zpath) as z:
        members = z.infolist()
        handoff.require(len(members) == 1 and members[0].filename == "public-site.tar.gz" and
                        not members[0].is_dir() and
                        0 < members[0].file_size <= handoff.MAX_BYTES+16*1024**2,
                        "unexpected artifact member")
        with z.open(members[0]) as source, bundle.open("xb") as target:
            remaining = members[0].file_size
            while remaining:
                chunk = source.read(min(1024**2, remaining))
                handoff.require(bool(chunk), "truncated artifact")
                target.write(chunk)
                remaining -= len(chunk)
            handoff.require(not source.read(1), "artifact member overflow")


def restore_prior(site, zpath, row, commit, current, now):
    # Validate in temporary storage; do not create a partially certified final tree.
    handoff.require(not site.exists(), "existing site preserved")
    site.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="prior-public-", dir=site.parent) as tmp:
        bundle, staging = Path(tmp)/"public-site.tar.gz", Path(tmp)/"site"
        unpack(zpath, bundle, row)
        handoff.restore(staging, bundle, commit, row["run_id"], handoff.file_sha(bundle), now)
        domains = {}
        for domain in ("portinatx", "pirineo"):
            core = json.loads((staging/domain/"api/core.json").read_text())
            stamp = utc(core["issued"])
            domains[domain] = dict(issued_utc=stamp.isoformat(),
                                   expires_utc=(stamp+timedelta(hours=4)).isoformat(),
                                   age_seconds=round((now-stamp).total_seconds(), 3))
        marker = dict(schema="pages-reuse/1", state="REUSED_VERIFIED_SNAPSHOT",
                      source_run=row["run_id"], source_attempt=row["attempt"],
                      source_artifact=row["artifact_id"], source_commit=commit,
                      publication_run=current, restored_utc=now.isoformat(), domains=domains,
                      new_observation=False, refreshed=False)
        with (staging/PROVENANCE).open("x", encoding="utf-8") as target:
            json.dump(marker, target, sort_keys=True, indent=2)
        handoff.require(not site.exists(), "existing site preserved")
        staging.rename(site)
        return marker


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--site", type=Path, required=True)
    p.add_argument("--commit", required=True)
    p.add_argument("--run-id", required=True)
    a = p.parse_args()
    handoff.check_identity(a.commit, a.run_id)
    runs = api(f"repos/{REPO}/actions/workflows/deploy.yml/runs?branch=main&head_sha={a.commit}&status=completed&per_page=10")
    row = candidate(runs["workflow_runs"], a.commit, a.run_id, datetime.now(timezone.utc))
    with tempfile.TemporaryDirectory(prefix="prior-public-zip-") as tmp:
        zpath = Path(tmp)/"artifact.zip"
        download(row, zpath)
        marker = restore_prior(a.site, zpath, row, a.commit, a.run_id, datetime.now(timezone.utc))
    print(json.dumps(marker, sort_keys=True))


if __name__ == "__main__":
    main()
