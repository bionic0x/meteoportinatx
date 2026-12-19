"""Preserve an exact radiation probe artifact with independent readback."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import zipfile
import json

from archive_store import GDriveStore

ARTIFACTS = {
    17214173306: (50271222528, 22133, "9949d85397a3a2fc21c307e063c4e4b40ac187ae1f04a69a5ac7adc2ae379fd7"),
    17216442581: (50274762434, 23072, "7fb5a0806e3369ff8922bed61cd95fdbd148644eda963303107537c3f8041780"),
}


def preserve(store, artifact_id, data):
    run, size, expected = ARTIFACTS[artifact_id]
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != size or digest != expected:
        raise ValueError("artifact size or SHA-256 mismatch")
    rel = f"alp/runs/radiation/{run}/{artifact_id}-{digest}.zip"
    status = store.put(rel, data)
    meta = store.stat(rel)
    if not meta or meta["sha256"] != digest or meta["size"] != size:
        raise RuntimeError("archive metadata verification failed")
    if store.get(rel) != data:
        raise RuntimeError("independent archive readback differs")
    receipt = {"artifact_id": artifact_id, "run_id": run, "sha256": digest,
               "bytes": size, "path": rel, "status": status, "readback_verified": True}
    return receipt


def main():
    store = GDriveStore()
    for artifact_id in ARTIFACTS:
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "original.zip"
            subprocess.run(["gh", "api", f"repos/bionic0x/meteoportinatx/actions/artifacts/{artifact_id}/zip"],
                           stdout=target.open("wb"), check=True)
            data = target.read_bytes()
            if not zipfile.is_zipfile(target):
                raise ValueError("not a ZIP")
            print(json.dumps(preserve(store, artifact_id, data)))


if __name__ == "__main__":
    main()
