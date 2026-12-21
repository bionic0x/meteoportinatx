"""One bounded hour of dispatches. Run on a trusted host with gh authenticated."""
import datetime as dt
import json
import subprocess
import sys
import time

REPO = "bionic0x/meteoportinatx"
WF = "sat-hour.yml"


def due(runs, now):
    recent = [r for r in runs if r["event"] in ("schedule", "workflow_dispatch")]
    if not recent:
        raise ValueError("No verifiable run history")
    for run in recent:
        if run["status"] != "completed":
            return False
        then = dt.datetime.fromisoformat(run["createdAt"].replace("Z", "+00:00"))
        if (now - then).total_seconds() < 570:
            return False
    return True


def tick():
    raw = subprocess.check_output(
        ["gh", "run", "list", "-R", REPO, "-w", WF, "-b", "main", "-L", "30",
         "--json", "createdAt,status,event"], timeout=45)
    if due(json.loads(raw), dt.datetime.now(dt.timezone.utc)):
        subprocess.run(["gh", "workflow", "run", WF, "-R", REPO, "--ref", "main", "-f", "adaptive=true"],
                       check=True, timeout=45)
        print("Requested", WF, flush=True)
    else:
        print("Recent or pending cycle", flush=True)


def watch():
    start = time.monotonic()
    failures = 0
    for i in range(6):
        time.sleep(max(0, start + i*600 - time.monotonic()))
        try:
            tick()
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            print("Unavailable", type(exc).__name__, flush=True)
            failures += 1
    if failures:
        raise SystemExit("Some dispatch checks failed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--once"]:
        tick()
    elif sys.argv[1:] == ["--one-hour"]:
        watch()
    else:
        raise SystemExit("Expected --once or --one-hour")
