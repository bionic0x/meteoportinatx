"""Copia permanente y verificada de los artefactos ALP fijados por run-id (#259, H04).

Los artefactos de GitHub Actions caducan (2027-01-16). Este script, lanzado solo por
`workflow_dispatch` en `main`, los descarga por id, comprueba el SHA-256 que GitHub
declaró al subirlos, los publica como assets de una Release de archivo y, en un
directorio limpio, los vuelve a descargar de la Release y verifica cada hash.

Nunca sobrescribe: si la Release ya existe, solo verifica lo que hay. Sin bibliotecas
externas; usa el CLI `gh` del runner. No es una autorización operativa ni un aviso.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import os
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs" / "datos" / "alp-semillas-manifest.json"
WORKFLOWS = ROOT / ".github" / "workflows"


def load(path: Path = MANIFEST) -> dict:
    doc = json.loads(path.read_text(encoding="utf-8"))
    rows = doc["artifacts"]
    if not rows or len({r["artifact_id"] for r in rows}) != len(rows):
        raise ValueError("manifest vacío o con artefactos repetidos")
    for r in rows:
        if not re.fullmatch(r"[0-9a-f]{64}", r["sha256"]) or not re.fullmatch(r"[\w.-]{1,80}", r["name"]):
            raise ValueError(f"entrada no válida: {r.get('artifact_id')}")
    if not re.fullmatch(r"archivo-alp-[\w.-]{1,60}", doc["release_tag"]):
        raise ValueError("etiqueta de Release no válida")
    return doc


def asset_name(row: dict) -> str:
    return f"{row['name']}-{row['artifact_id']}.zip"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_dir(folder: Path, doc: dict) -> list[str]:
    """Lista de problemas (vacía si todo coincide)."""
    problems = []
    for row in doc["artifacts"]:
        p = folder / asset_name(row)
        if not p.is_file():
            problems.append(f"falta {p.name}")
        elif sha256(p) != row["sha256"]:
            problems.append(f"hash distinto en {p.name}")
    return problems


def pinned_alp_runs(workflows: Path = WORKFLOWS) -> set[int]:
    """Todos los run-id fijados, aunque no se pueda leer el nombre del artefacto."""
    runs = set()
    for wf in workflows.glob("alp-*.yml"):
        runs |= {int(x) for x in re.findall(r"(?:run-id:\s*|--run-id\s+)([0-9]+)", wf.read_text(encoding="utf-8"))}
    return runs


def pinned_alp_artifact_ids(workflows: Path = WORKFLOWS) -> set[int]:
    ids = set()
    for wf in workflows.glob("alp-*.yml"):
        text = wf.read_text(encoding="utf-8")
        ids |= {int(x) for x in re.findall(r"(?:actions/artifacts/|--artifact-id\s+)([0-9]+)", text)}
    return ids


def pinned_alp_pairs(workflows: Path = WORKFLOWS) -> set[tuple[int, str]]:
    """(run-id, nombre de artefacto) de cada `actions/download-artifact` fijado en alp-*.yml."""
    pairs = set()
    for wf in workflows.glob("alp-*.yml"):
        text = wf.read_text(encoding="utf-8")
        pairs |= {(int(r), n) for r, n in re.findall(r"--run-id\s+([0-9]+)\s+--name\s+([\w.-]+)", text)}
        for block in re.split(r"\n\s*-\s+(?:name:|uses:)", text):
            run = re.search(r"run-id:\s*([0-9]+)", block)
            name = re.search(r"\bname:\s*['\"]?([\w.-]+)", block)
            if run and name:
                pairs.add((int(run.group(1)), name.group(1)))
    return pairs


def gh(args: list[str], *, run=subprocess.run, **kw):
    return run(["gh", *args], check=True, **kw)


def download(doc: dict, out: Path, repo: str, *, run=subprocess.run) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for row in doc["artifacts"]:
        target = out / asset_name(row)
        with target.open("wb") as f:
            gh(["api", f"repos/{repo}/actions/artifacts/{row['artifact_id']}/zip"], run=run, stdout=f)
    problems = verify_dir(out, doc)
    if problems:
        raise SystemExit("descarga no verificada: " + "; ".join(problems))


def write_sidecars(doc: dict, folder: Path) -> list[Path]:
    sums = folder / "SHA256SUMS.txt"
    sums.write_text("".join(f"{r['sha256']}  {asset_name(r)}\n" for r in doc["artifacts"]), encoding="utf-8")
    man = folder / "alp-semillas-manifest.json"
    man.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return [sums, man]


def release_exists(tag: str, repo: str, *, run=subprocess.run) -> bool:
    """True/False solo con respuesta clara; cualquier otro error detiene (no se crea a ciegas)."""
    res = run(["gh", "release", "view", tag, "--repo", repo, "--json", "tagName"], capture_output=True, text=True)
    if res.returncode == 0:
        return True
    if "release not found" in (getattr(res, "stderr", "") or "").lower():
        return False
    raise SystemExit("no se pudo comprobar si la Release existe: " + (getattr(res, "stderr", "") or "error desconocido")[:200])


def publish(doc: dict, folder: Path, repo: str, target_sha: str, *, run=subprocess.run) -> str:
    tag = doc["release_tag"]
    if release_exists(tag, repo, run=run):
        return "exists"
    files = [str(folder / asset_name(r)) for r in doc["artifacts"]] + [str(p) for p in write_sidecars(doc, folder)]
    notes = ("Copia permanente de los artefactos ALP fijados por run-id (caducan el 2027-01-16). "
             "Cada asset conserva el SHA-256 que GitHub declaró al subirlo; ver SHA256SUMS.txt y "
             "alp-semillas-manifest.json. Archivo de laboratorio: no es una release del producto ni un aviso.")
    gh(["release", "create", tag, "--repo", repo, "--prerelease", "--target", target_sha,
        "--title", "ALP · semillas de evidencia 2026-12 (archivo)", "--notes", notes, *files], run=run)
    return "created"


def restore(doc: dict, folder: Path, repo: str, *, run=subprocess.run) -> None:
    folder.mkdir(parents=True, exist_ok=False)
    gh(["release", "download", doc["release_tag"], "--repo", repo, "--dir", str(folder)], run=run)
    problems = verify_dir(folder, doc)
    if problems:
        raise SystemExit("restauración no verificada: " + "; ".join(problems))


def find(doc: dict, *, run_id: int | None = None, name: str | None = None, artifact_id: int | None = None) -> dict:
    rows = [r for r in doc["artifacts"]
            if (artifact_id is not None and r["artifact_id"] == artifact_id)
            or (artifact_id is None and r["run_id"] == run_id and r["name"] == name)]
    if len(rows) != 1:
        raise SystemExit(f"semilla no encontrada (o ambigua) en el manifest: run={run_id} name={name} id={artifact_id}")
    return rows[0]


def safe_extract(archive: Path, dest: Path) -> int:
    """Extrae como `actions/download-artifact`: el contenido del ZIP dentro de dest.
    Rechaza rutas absolutas o que salgan de dest."""
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            target = (root / info.filename).resolve()
            if info.filename.startswith(("/", "\\")) or (target != root and root not in target.parents):
                raise SystemExit(f"ruta insegura en la semilla: {info.filename}")
        z.extractall(root)
        return len(z.infolist())


API = "https://api.github.com"
MAX_SEED_BYTES = 50 * 1024 * 1024


def http_get(url: str, *, accept: str = "application/vnd.github+json") -> bytes:
    """GET por la API REST (o la descarga pública del asset). Usa GH_TOKEN si existe."""
    headers = {"Accept": accept, "User-Agent": "meteoportinatx-alp-seeds", "X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token and url.startswith(API):
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
        data = r.read(MAX_SEED_BYTES + 1)
    if len(data) > MAX_SEED_BYTES:
        raise SystemExit("semilla demasiado grande")
    return data


def fetch(doc: dict, row: dict, repo: str, *, path: Path | None = None, zip_out: Path | None = None,
          get=http_get) -> Path:
    """Descarga una semilla de la Release de archivo por la API REST, verifica su SHA-256
    y la extrae en path (como download-artifact) o la deja tal cual en zip_out."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise SystemExit("repositorio no válido")
    name = asset_name(row)
    rel = json.loads(get(f"{API}/repos/{repo}/releases/tags/{doc['release_tag']}"))
    assets = [a for a in rel.get("assets", []) if a.get("name") == name]
    if len(assets) != 1:
        raise SystemExit(f"la Release {doc['release_tag']} no tiene la semilla {name}")
    data = get(f"{API}/repos/{repo}/releases/assets/{assets[0]['id']}", accept="application/octet-stream")
    if hashlib.sha256(data).hexdigest() != row["sha256"]:
        raise SystemExit(f"semilla no verificada: {name}")
    if zip_out is not None:
        zip_out.parent.mkdir(parents=True, exist_ok=True)
        zip_out.write_bytes(data)
        return zip_out
    with tempfile.TemporaryDirectory(prefix="alp-seed-") as td:
        got = Path(td) / name
        got.write_bytes(data)
        safe_extract(got, path)
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    for name in ("download", "publish", "restore"):
        p = sub.add_parser(name)
        p.add_argument("--dir", type=Path, required=True)
        p.add_argument("--repo", required=True)
        if name == "publish":
            p.add_argument("--target", required=True)
    f = sub.add_parser("fetch", help="restaura una semilla desde la Release (sustituye a download-artifact)")
    f.add_argument("--repo", required=True)
    f.add_argument("--run-id", type=int)
    f.add_argument("--name")
    f.add_argument("--artifact-id", type=int)
    out = f.add_mutually_exclusive_group(required=True)
    out.add_argument("--path", type=Path, help="extrae el contenido aquí")
    out.add_argument("--zip", type=Path, help="guarda el ZIP original sin reempaquetar")
    a = ap.parse_args(argv)
    doc = load()
    if a.cmd == "fetch":
        if (a.artifact_id is None) == (a.run_id is None or a.name is None):
            ap.error("usa --artifact-id, o bien --run-id y --name")
        row = find(doc, run_id=a.run_id, name=a.name, artifact_id=a.artifact_id)
        where = fetch(doc, row, a.repo, path=a.path, zip_out=a.zip)
        print(f"semilla {asset_name(row)} verificada y restaurada en {where}")
        return 0
    if a.cmd == "check":
        have = {(r["run_id"], r["name"]) for r in doc["artifacts"]}
        missing = (pinned_alp_pairs() - have) | {(r, "?") for r in pinned_alp_runs() - {r for r, _ in have}}
        missing |= {(i, "artifact-id") for i in pinned_alp_artifact_ids() - {r["artifact_id"] for r in doc["artifacts"]}}
        if missing:
            print("artefactos ALP fijados sin copia en el manifest: " + ", ".join(f"{r}/{n}" for r, n in sorted(missing)))
            return 1
        print(f"manifest OK: {len(doc['artifacts'])} artefactos cubren todos los run-id ALP fijados")
        return 0
    if a.cmd == "download":
        download(doc, a.dir, a.repo)
        print(f"descargados y verificados {len(doc['artifacts'])} artefactos")
    elif a.cmd == "publish":
        print("Release " + publish(doc, a.dir, a.repo, a.target))
    else:
        restore(doc, a.dir, a.repo)
        print(f"restaurados desde la Release y verificados {len(doc['artifacts'])} artefactos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
