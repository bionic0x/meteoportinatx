#!/usr/bin/env python3
"""DATA-PERSIST: empaqueta una instantánea de los datos publicados y del estado nival para un archivo externo.

No publica nada ni contiene credenciales: escribe una carpeta con los ficheros comprimidos y un manifiesto con
SHA-256, encadenado al manifiesto anterior. El envío al repositorio privado lo hace el workflow `archive.yml`,
inerte hasta que el titular define `vars.ARCHIVE_REPO` y `secrets.ARCHIVE_TOKEN` (docs/DATA-PERSIST.md).

    python scripts/archive_snapshot.py --out ARCHIVO [--base-url URL] [--nivo] [--sin-red]

La cadena de hashes **no es antimanipulación** (quien controle el repositorio puede recalcularla): detecta
corrupciones y huecos, no fraude. Un dato ausente se registra como ausente en el manifiesto, nunca como cero.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from portus_policy import AFFECTED, require_public_safe  # noqa: E402

BASE_URL = "https://bionic0x.github.io/meteoportinatx/"
PARTS = {"portinatx": ["core", "radar", "series", "atmos", "sat", "mar", "modx", "forense"],
         "pirineo": ["core", "grid", "series", "extended"]}          # dem es estático: no se archiva en cada ciclo
NIVO_URL = "https://meteofrance.s3.sbg.io.cloud.ovh.net/data/REF_CC/NIVO/donnees_nivologiques_{year}.csv.gz"
NIVO_MASSIFS = {"69", "70", "71", "72", "73", "74"}
MANIFEST = "manifest.json"
VERSION = 1


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def snapshot_dir(root, when):
    """Carpeta AAAA/MM/DD/HHMMZ (UTC) de una instantánea."""
    return Path(root) / when.strftime("%Y/%m/%d/%H%MZ")


def gz(data):
    """gzip determinista (mtime = 0): el mismo contenido da el mismo hash."""
    return gzip.compress(data, compresslevel=9, mtime=0)


def nivo_extract(raw_gz, massifs=NIVO_MASSIFS):
    """Filas de los macizos pedidos, terreno llano (exposición −1), todas las altitudes y fechas del año."""
    text = gzip.decompress(raw_gz).decode("utf-8", errors="replace")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    head, body = rows[0], rows[1:]
    ix = {k: i for i, k in enumerate(head)}
    keep = [r for r in body if r[ix["num_massif"]] in massifs and r[ix["exposition"]] == "-1"]
    out = io.StringIO()
    w = csv.writer(out, delimiter=";", lineterminator="\n")
    w.writerow(head)
    w.writerows(keep)
    last = max((r[ix["dat"]] for r in keep), default=None)
    return out.getvalue().encode("utf-8"), last


def build_manifest(files, captured, prev_sha, meta):
    """files: {nombre: bytes|None}. None = no se pudo obtener (se registra como ausente)."""
    return {"version": VERSION, "capturado_utc": captured.isoformat(timespec="seconds"),
            "manifiesto_anterior_sha256": prev_sha,
            "ficheros": {k: ({"sha256": sha256(v), "bytes": len(v)} if v is not None else {"estado": "AUSENTE"})
                         for k, v in sorted(files.items())},
            **meta}


def latest_manifest(root):
    """Ruta del manifiesto más reciente bajo root, o None."""
    found = sorted(Path(root).glob("*/*/*/*/" + MANIFEST))
    return found[-1] if found else None


def fetch(url, timeout=60):
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return resp.read()


def collect(base_url, with_nivo, now, getter=fetch):
    files, meta = {}, {"emision": {}, "errores": []}
    for dom, parts in PARTS.items():
        for p in parts:
            name = f"{dom}/{p}.json.gz"
            try:
                raw = getter(f"{base_url}{dom}/api/{p}.json")
                if dom == "portinatx" and p in AFFECTED:
                    require_public_safe(p, json.loads(raw))
                files[name] = gz(raw)
                if p == "core":
                    meta["emision"][dom] = json.loads(raw).get("issued")
            except Exception as exc:  # noqa: BLE001 — se registra como ausente; nunca se rellena
                files[name] = None
                meta["errores"].append(f"{name}: {type(exc).__name__}")
    if with_nivo:
        name = "nivo/simulacion_nivologica_69-74_llano.csv.gz"
        try:
            data, last = nivo_extract(getter(NIVO_URL.format(year=now.year)))
            files[name] = gz(data)
            meta["nivo_ultima_fecha"] = last
        except Exception as exc:  # noqa: BLE001
            files[name] = None
            meta["errores"].append(f"{name}: {type(exc).__name__}")
    return files, meta


def write_snapshot(root, files, meta, now):
    d = snapshot_dir(root, now)
    d.mkdir(parents=True, exist_ok=False)
    prev = latest_manifest(root)
    prev_sha = sha256(prev.read_bytes()) if prev and prev.parent != d else None
    for name, data in files.items():
        if data is not None:
            (d / name).parent.mkdir(parents=True, exist_ok=True)
            (d / name).write_bytes(data)
    m = build_manifest(files, now, prev_sha, meta)
    (d / MANIFEST).write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d, m


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, type=Path, help="raíz del archivo (checkout del repositorio privado)")
    ap.add_argument("--base-url", default=BASE_URL)
    ap.add_argument("--nivo", action="store_true", help="incluir el extracto diario del CSV nivológico")
    a = ap.parse_args(argv)
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    files, meta = collect(a.base_url, a.nivo, now)
    d, m = write_snapshot(a.out, files, meta, now)
    missing = [k for k, v in m["ficheros"].items() if "estado" in v]
    print(f"{d}: {len(m['ficheros']) - len(missing)} ficheros, {len(missing)} ausentes")


if __name__ == "__main__":
    main()
