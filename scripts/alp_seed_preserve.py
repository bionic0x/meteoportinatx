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
        runs |= {int(x) for x in re.findall(r"run-id:\s*([0-9]+)", wf.read_text(encoding="utf-8"))}
    return runs


def pinned_alp_pairs(workflows: Path = WORKFLOWS) -> set[tuple[int, str]]:
    """(run-id, nombre de artefacto) de cada `actions/download-artifact` fijado en alp-*.yml."""
    pairs = set()
    for wf in workflows.glob("alp-*.yml"):
        for block in re.split(r"\n\s*-\s+(?:name:|uses:)", wf.read_text(encoding="utf-8")):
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
    a = ap.parse_args(argv)
    doc = load()
    if a.cmd == "check":
        have = {(r["run_id"], r["name"]) for r in doc["artifacts"]}
        missing = (pinned_alp_pairs() - have) | {(r, "?") for r in pinned_alp_runs() - {r for r, _ in have}}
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
