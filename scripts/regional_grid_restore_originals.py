"""Restaura de Drive un original de las repeticiones regionales y lo deja listo para volver a publicarlo como artefacto.

Los artefactos de GitHub caducan (los primeros, el 2-1-2027). La copia privada se identifica por tamaño y SHA-256 en
regional_grid_archive_originals.PINS; aquí no se descarga nada de GitHub ni de proveedores.
"""
import argparse
import io
import json
import os
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from regional_grid_archive_originals import PINS, checked_existing  # noqa: E402

BY_NAME = {row[3]: aid for aid, row in PINS.items()}


def restore(store, name, target):
    """Extrae el original verificado; `verify` ya rechaza rutas peligrosas, duplicados y ZIP dañados."""
    aid = BY_NAME[name]
    raw = checked_existing(store, aid)
    if raw is None:
        raise FileNotFoundError("private original missing")
    target.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        archive.extractall(target)
        members = len(archive.infolist())
    run, size, digest, _, _ = PINS[aid]
    return {"name": name, "artifact_id": aid, "original_run_id": run, "bytes": size, "sha256": digest,
            "members": members, "source": "private_drive_archive"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--name", choices=sorted(BY_NAME), required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if (os.environ.get("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx" or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"):
        raise PermissionError("trusted main only")
    from archive_store import GDriveStore
    print(json.dumps(restore(GDriveStore(), a.name, a.out)))


if __name__ == "__main__":
    main()
