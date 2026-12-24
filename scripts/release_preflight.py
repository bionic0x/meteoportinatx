"""Read-only, exact-commit software release preflight. Never creates tags."""
import argparse
import ast
import json
from pathlib import Path
import re
import subprocess
from datetime import datetime, timezone

REPO = "bionic0x/meteoportinatx"
WORKFLOWS = {
    "ci": (413217871, ".github/workflows/ci.yml"),
    "macos": (466084472, ".github/workflows/macos-portability.yml"),
    "pages": (413245405, ".github/workflows/deploy.yml"),
    "parity": (414855271, ".github/workflows/backend-parity.yml"),
}


def validate_identity(sha, version):
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise ValueError("full candidate SHA required")
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version):
        raise ValueError("stable version required")


def validate_remote_refs(raw, sha, version):
    """Only an exact current main and an absent tag permit a new handoff."""
    validate_identity(sha, version)
    rows = []
    for line in raw.splitlines():
        fields = line.split("\t")
        if len(fields) != 2 or not re.fullmatch(r"[a-f0-9]{40}", fields[0]):
            raise ValueError("invalid remote ref response")
        rows.append(tuple(fields))
    if rows != [(sha, "refs/heads/main")]:
        raise ValueError("main advanced, tag exists, or remote refs ambiguous")
    return {"main_sha": sha, "tag": "v" + version, "tag_state": "ABSENT"}


def check_remote_refs(sha, version):
    validate_identity(sha, version)
    tag = "refs/tags/v" + version
    raw = subprocess.check_output(
        ["git", "ls-remote", "https://github.com/" + REPO + ".git",
         "refs/heads/main", tag, tag + "^{}"], text=True, timeout=30)
    return validate_remote_refs(raw, sha, version)


def validate_run(kind, run_id, run, sha):
    workflow, path = WORKFLOWS[kind]
    expected = {"id": run_id, "workflow_id": workflow, "path": path,
                "head_sha": sha, "head_branch": "main", "event": "push",
                "status": "completed", "conclusion": "success"}
    if any(run.get(k) != v for k, v in expected.items()):
        raise ValueError(kind + " run identity or conclusion mismatch")
    if any((run.get(k) or {}).get("full_name") != REPO
           for k in ("repository", "head_repository")):
        raise ValueError(kind + " repository mismatch")
    attempt = run.get("run_attempt")
    if type(attempt) is not int or attempt < 1:
        raise ValueError(kind + " missing run attempt")
    return {"id": run_id, "attempt": attempt, "workflow_id": workflow,
            "head_sha": sha, "conclusion": "success"}


def validate_version(candidate, version):
    status = json.loads((candidate / "RELEASE_STATUS.json").read_text(encoding="utf-8"))
    tree = ast.parse((candidate / "src/meteo_version.py").read_text(encoding="utf-8"))
    values = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in ("PRODUCT_VERSION", "LAST_RELEASE"):
                    if target.id in values:
                        raise ValueError("duplicate version assignment")
                    values[target.id] = ast.literal_eval(node.value)
    if (values != {"PRODUCT_VERSION": version, "LAST_RELEASE": version}
            or status.get("release") != version
            or status.get("working_version") != version
            or not status.get("components")
            or set(status["components"].values()) != {version}):
        raise ValueError("candidate version mismatch")


def get_run(run_id):
    if type(run_id) is not int or run_id < 1:
        raise ValueError("positive run ID required")
    return json.loads(subprocess.run(
        ["gh", "api", f"repos/{REPO}/actions/runs/{run_id}"],
        check=True, stdout=subprocess.PIPE, timeout=30).stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--refs-only", action="store_true")
    for kind in WORKFLOWS:
        parser.add_argument("--" + kind, type=int)
    args = parser.parse_args()
    validate_identity(args.sha, args.version)
    refs = check_remote_refs(args.sha, args.version)
    if args.refs_only:
        print(json.dumps({"schema":"meteo-release-ref-check/1","refs":refs,
                          "publication_performed":False},sort_keys=True))
        return
    if args.candidate is None or any(getattr(args,k) is None for k in WORKFLOWS):
        parser.error("--candidate and the four run IDs are required")
    actual = subprocess.check_output(["git", "-C", str(args.candidate), "rev-parse", "HEAD"],
                                     text=True, timeout=10).strip()
    if actual != args.sha:
        raise ValueError("candidate checkout mismatch")
    validate_version(args.candidate, args.version)
    runs = {kind: validate_run(kind, getattr(args, kind), get_run(getattr(args, kind)), args.sha)
            for kind in WORKFLOWS}
    print(json.dumps({"schema": "meteo-release-run-preflight/1",
                      "checked_at": datetime.now(timezone.utc).isoformat(),
                      "sha": args.sha, "version": args.version, "runs": runs, "refs": refs,
                      "run_evidence_pass": True, "publication_performed": False,
                      "scientific_skill_verified": False}, sort_keys=True))


if __name__ == "__main__":
    main()
