"""Read-only acceptance of an already published immutable stable release.

Unlike pre-publication #629, the canonical tag MUST exist. A successful
historical deployment is not proof of present exact-origin availability.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess

from release_preflight import REPO, validate_identity, validate_run, validate_version, get_run


def published_refs(raw, sha, version):
    validate_identity(sha,version)
    tag="refs/tags/v"+version
    rows={}
    for line in raw.splitlines():
        fields=line.split("\t")
        if len(fields)!=2 or not re.fullmatch(r"[a-f0-9]{40}",fields[0]) or fields[1] in rows:
            raise ValueError("ambiguous remote refs")
        rows[fields[1]]=fields[0]
    if set(rows) not in ({"refs/heads/main",tag},{"refs/heads/main",tag,tag+"^{}"}):
        raise ValueError("canonical published tag required")
    if rows.get(tag+"^{}",rows[tag])!=sha:
        raise ValueError("published tag target differs")
    return {"main_sha":rows["refs/heads/main"],"tag":"v"+version,
            "tag_object_sha":rows[tag],"tag_commit_sha":sha,"tag_state":"PRESENT_EXACT"}


def published_metadata(doc,version):
    if (doc.get("tag_name")!="v"+version or doc.get("draft") is not False
            or doc.get("prerelease") is not False or type(doc.get("id")) is not int):
        raise ValueError("published stable release required")
    stamp=datetime.fromisoformat(doc["published_at"].replace("Z","+00:00"))
    if stamp.utcoffset() is None or stamp>datetime.now(timezone.utc):
        raise ValueError("publication chronology")
    return {"release_id":doc["id"],"tag":doc["tag_name"],"published_at":stamp.isoformat()}


def refs(sha,version):
    tag="refs/tags/v"+version
    raw=subprocess.check_output(["git","ls-remote","https://github.com/"+REPO+".git",
                                "refs/heads/main",tag,tag+"^{}"],text=True,timeout=30)
    meta=json.loads(subprocess.check_output(["gh","api",f"repos/{REPO}/releases/tags/v{version}"],timeout=30))
    return {**published_refs(raw,sha,version),**published_metadata(meta,version)}


def required_runs(version,ci,pages,macos=None):
    """Up to v0.7.3 the CI run contained the macOS job; later releases need its own run."""
    runs={"ci":ci,"pages":pages}
    if tuple(map(int,version.split(".")))>(0,7,3):
        if macos is None:
            raise ValueError("macOS portability run required after v0.7.3")
        runs["macos"]=macos
    elif macos is not None:
        raise ValueError("macOS evidence up to v0.7.3 is inside the CI run")
    return runs


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sha",required=True);p.add_argument("--version",required=True)
    p.add_argument("--candidate",required=True,type=Path)
    p.add_argument("--ci",required=True,type=int);p.add_argument("--pages",required=True,type=int)
    p.add_argument("--macos",type=int,help="macOS portability run; up to v0.7.3 it was a job of the CI run")
    a=p.parse_args()
    validate_identity(a.sha,a.version)
    identity=refs(a.sha,a.version)
    actual=subprocess.check_output(["git","-C",str(a.candidate),"rev-parse","HEAD"],text=True,timeout=10).strip()
    if actual!=a.sha:
        raise ValueError("checkout differs from immutable release")
    subprocess.run(["git","-C",str(a.candidate),"merge-base","--is-ancestor",a.sha,identity["main_sha"]],
                   check=True,timeout=10)
    validate_version(a.candidate,a.version)
    wanted=required_runs(a.version,a.ci,a.pages,a.macos)
    runs={k:validate_run(k,v,get_run(v),a.sha) for k,v in wanted.items()}
    # Re-check the canonical publication identity; main may legitimately move.
    after=refs(a.sha,a.version)
    for k in ("tag_object_sha","tag_commit_sha","release_id","published_at"):
        if identity[k]!=after[k]:
            raise ValueError("publication identity changed during audit")
    print(json.dumps({"schema":"meteo-published-release-evidence/1","sha":a.sha,
                      "version":a.version,"refs":after,"runs":runs,
                      "historical_run_evidence_pass":True,"live_origins_verified":False,
                      "publication_performed":False,"scientific_skill_verified":False},sort_keys=True))


if __name__=="__main__":
    main()
