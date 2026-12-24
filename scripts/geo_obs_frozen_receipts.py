"""Read a frozen GitHub artifact: the versioned copy first, the Actions artifact otherwise.

Actions artifacts expire. The copy never replaces verification: every caller keeps
checking its own pinned size and SHA-256 against the returned bytes."""
import json
import re
import subprocess
from pathlib import Path

FROZEN = Path(__file__).resolve().parents[1] / "docs/datos/geo-obs/recibos-congelados"


def artifact_zip(artifact_id, timeout=30, root=FROZEN):
    if not re.fullmatch(r"[0-9]{6,20}", str(artifact_id)):
        raise ValueError("artifact identity")
    local = Path(root) / f"{artifact_id}.zip"
    if local.is_file():
        return local.read_bytes()
    return subprocess.run(["gh", "api", f"repos/bionic0x/meteoportinatx/actions/artifacts/{artifact_id}/zip"],
                          capture_output=True, check=True, timeout=timeout).stdout


def artifact_metadata(artifact_id, timeout=30, root=FROZEN):
    """(metadata, source). GitHub stays the independent witness while it still answers;
    the versioned copy is only used once the record is gone, and says so."""
    if not re.fullmatch(r"[0-9]{6,20}", str(artifact_id)):
        raise ValueError("artifact identity")
    try:
        raw = subprocess.run(["gh", "api", f"repos/bionic0x/meteoportinatx/actions/artifacts/{artifact_id}"],
                             capture_output=True, check=True, timeout=timeout).stdout
        return json.loads(raw), "GITHUB_API"
    except subprocess.CalledProcessError as exc:
        local = Path(root) / f"{artifact_id}.metadata.json"
        answer = (exc.stderr or b"") + (exc.stdout or b"")
        if not (b"HTTP 404" in answer or b"HTTP 410" in answer) or not local.is_file():
            raise
        return json.loads(local.read_text(encoding="utf-8")), "VERSIONED_COPY"
