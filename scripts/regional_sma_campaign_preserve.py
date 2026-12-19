#!/usr/bin/env python3
"""Archive exact SMA campaign ZIPs; no observation admission or forecast acquisition."""
import argparse
import datetime as dt
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
import zipfile

from archive_store import GDriveStore, LocalStore, check_quota
import regional_sma_observation_campaign as campaign

REPO = "bionic0x/meteoportinatx"
NAME = "regional-sma-campaign"
MAX_ZIP = 5 * 1024 * 1024
MAX_EXPANDED = 8 * 1024 * 1024
RESERVE = 1_000_000_000
INITIAL = {"run_id": 50519411844, "artifact_id": 17322686239, "bytes": 8760,
           "sha256": "865015aa328abd49acfd501b01940e23933908e48700e5e284ff88e223be3b70",
           "name": NAME}

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def validate_pin(pin):
    if (pin.get("name") != NAME or any(type(pin.get(k)) is not int or pin[k] <= 0
            for k in ("run_id", "artifact_id", "bytes"))
            or pin["bytes"] > MAX_ZIP
            or not re.fullmatch(r"[a-f0-9]{64}", str(pin.get("sha256")))):
        raise ValueError("invalid campaign artifact pin")
    return pin

def discover(run, aid, digest, fetch=None):
    if fetch is None:
        fetch = lambda endpoint: json.loads(subprocess.check_output(
            ["gh", "api", endpoint], timeout=60))
    if type(run) is not int or run <= 0 or type(aid) is not int or aid <= 0:
        raise ValueError("invalid run or artifact identity")
    obj = fetch(f"repos/{REPO}/actions/runs/{run}/artifacts?per_page=100")
    items = obj["artifacts"]
    if obj["total_count"] != len(items) or len(items) > 100:
        raise ValueError("incomplete artifact roster")
    matches = [a for a in items if a.get("name") == NAME]
    if len(matches) != 1:
        raise ValueError("ambiguous campaign artifact")
    a = matches[0]
    h = str(digest).removeprefix("sha256:")
    if a.get("id") != aid or a.get("expired") is not False or a.get("digest") != "sha256:" + h:
        raise ValueError("upload/API identity mismatch")
    return validate_pin({"run_id": run, "artifact_id": aid, "bytes": a["size_in_bytes"],
                         "sha256": h, "name": NAME})

def path_for(pin):
    validate_pin(pin)
    return f"regional/replay-originals/{pin['run_id']}/{pin['artifact_id']}-{pin['sha256']}.zip"

def verify(pin, raw):
    validate_pin(pin)
    if len(raw) != pin["bytes"] or sha(raw) != pin["sha256"]:
        raise ValueError("original ZIP size or digest mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries = z.infolist()
        names = [e.filename for e in entries]
        if (len(names) != 2 or set(names) != {"manifest.json", "estatneu.html"}
                or sum(e.file_size for e in entries) > MAX_EXPANDED
                or z.testzip() is not None):
            raise ValueError("invalid campaign ZIP")
        mr = z.read("manifest.json")
        raw_html = z.read("estatneu.html")
    m = json.loads(mr)
    if (m.get("schema") != "regional-sma-campaign/1"
            or m.get("state") != "RAW_OBSERVATION_CANDIDATES"
            or m.get("file") != "estatneu.html"
            or m.get("source_sha256") != sha(raw_html)
            or m.get("admitted_observations") != 0
            or m.get("calibrated") is not False):
        raise ValueError("invalid observation manifest")
    captured = dt.datetime.fromisoformat(m["retrieved_utc"])
    if captured.utcoffset() != dt.timedelta(0) or not campaign.FIRST <= captured.date() <= campaign.LAST:
        raise ValueError("outside campaign or non-UTC timestamp")
    parsed = campaign.extract(raw_html, captured)
    if any(m.get(k) != v for k, v in parsed.items()):
        raise ValueError("observation replay differs")
    return {"bulletin_sha256": sha(raw_html), "manifest_sha256": sha(mr),
            "captured_utc": captured.isoformat(), "observations": len(parsed["observations"])}

def download(aid):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "original.zip"
        with path.open("wb") as f:
            subprocess.run(["gh", "api", f"repos/{REPO}/actions/artifacts/{aid}/zip"],
                           stdout=f, check=True, timeout=90)
        if path.stat().st_size > MAX_ZIP:
            raise ValueError("download exceeds ZIP limit")
        return path.read_bytes()

def existing(store, pin):
    rel = path_for(pin)
    meta = store.stat(rel)
    if meta is None:
        return None
    if meta["size"] != pin["bytes"] or meta["sha256"] != pin["sha256"]:
        raise ValueError("existing archive metadata mismatch")
    raw = store.get(rel)
    verify(pin, raw)
    return raw

def preserve(store, pin, retrieve=download):
    raw = existing(store, pin)
    if raw is not None:
        status = "verified_existing"
    else:
        if check_quota(store.quota(), pin["bytes"] + RESERVE) is not True:
            raise RuntimeError("insufficient or unknown quota")
        raw = retrieve(pin["artifact_id"])
        verify(pin, raw)
        status = store.put(path_for(pin), raw)
        if existing(store, pin) != raw:
            raise RuntimeError("archive readback differs")
    return {**pin, **verify(pin, raw), "path": path_for(pin), "status": status,
            "backend": store.name, "readback_verified": True}

def selftest():
    from unittest.mock import patch
    captured = dt.datetime(2026, 12, 19, 17, tzinfo=dt.timezone.utc)
    html = ("<p>Elaborat el 19/12/2026 16:00, vàlid fins el 20/12/2026</p><p>"
            + campaign.LABEL + "</p><table><tr><th></th><th>19/12/2026</th></tr>"
            "<tr><td>Sorteny</td><td>0 cm</td></tr></table>").encode()
    m = {"schema": "regional-sma-campaign/1", "state": "RAW_OBSERVATION_CANDIDATES",
         "file": "estatneu.html", "source_sha256": sha(html), "retrieved_utc": captured.isoformat(),
         "admitted_observations": 0, **campaign.extract(html, captured)}
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("manifest.json", json.dumps(m))
        z.writestr("estatneu.html", html)
    raw = b.getvalue()
    pin = {"run_id": 1, "artifact_id": 2, "bytes": len(raw), "sha256": sha(raw), "name": NAME}
    item = {"id": 2, "name": NAME, "expired": False, "digest": "sha256:" + sha(raw),
            "size_in_bytes": len(raw)}
    assert discover(1, 2, sha(raw), lambda _: {"total_count": 1, "artifacts": [item]}) == pin
    for bad in ({"total_count": 2, "artifacts": [item]},
                {"total_count": 1, "artifacts": [{**item, "id": 3}]}):
        try:
            discover(1, 2, sha(raw), lambda _: bad)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid artifact roster accepted")
    with tempfile.TemporaryDirectory() as d:
        store = LocalStore(Path(d))
        with patch.object(store, "quota", return_value={"libre_bytes": 2*RESERVE}):
            assert preserve(store, pin, lambda _: raw)["readback_verified"]
        assert preserve(store, pin, lambda _: (_ for _ in ()).throw(AssertionError("network")))["status"] == "verified_existing"
        assert store.get(path_for(pin)) == raw
    try:
        verify(pin, raw[:-1])
    except ValueError:
        pass
    else:
        raise AssertionError("corrupt ZIP accepted")
    print("SMA recurring private archive selftest OK")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest", action="store_true")
    args = p.parse_args()
    if args.selftest:
        selftest()
        return
    if (os.environ.get("GITHUB_REPOSITORY") != REPO
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") not in ("push", "schedule", "workflow_dispatch")):
        raise PermissionError("trusted main campaign only")
    run = int(os.environ["GITHUB_RUN_ID"])
    pin = discover(run, int(os.environ["SMA_ARTIFACT_ID"]), os.environ["SMA_ARTIFACT_DIGEST"])
    store = GDriveStore()
    # Protect the current observation first. Backfill the pinned first integrated
    # capture idempotently; existing private bytes never depend on Actions retention.
    for entry in (pin, INITIAL):
        if entry == INITIAL and pin == INITIAL:
            continue
        print(json.dumps(preserve(store, entry), ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
