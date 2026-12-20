#!/usr/bin/env python3
"""#18/#23 — ¿el backend desplegado sirve la versión y el código que declara el repositorio?

1. Versión: `version` de `<backend>/healthz` debe coincidir con `components.public_api` de RELEASE_STATUS.json.
2. Commit: `commit` de `/healthz` (RENDER_GIT_COMMIT) debe ser igual o posterior (`git merge-base
   --is-ancestor`) al último commit de la rama comprobada que tocó BACKEND_PATHS. Si el backend no informa
   commit, falla: sin él no se puede descartar que Render vaya por detrás (UNKNOWN no es «al día»).
Sale con 1 si algo falla o el backend no responde; con 0 si todo coincide. Solo lectura: no despliega
nada ni envía credenciales. Render Free puede tardar ~1 min en despertar.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BACKEND = "https://meteoportinatx-backend-free.onrender.com"
# Código que ejecuta el servicio de Render: `nowcast_backend.py serve` lanza `nowcast.py export`, que importa
# la mayoría de módulos de src/ (y lee datos como src/pirineo_orografia.json); render.yaml fija el arranque.
# Se incluye todo src/*.py y src/*.json en vez del cierre exacto de imports para no perder un módulo nuevo:
# el coste es algún aviso de más, nunca dar por al día un backend atrasado. HTML/JS los publica Pages.
# permisos/*.json: el backend los lee al ejecutarse (permisos de fuentes, p. ej. CNP).
BACKEND_PATHS = ("src/*.py", "src/*.json", "permisos/*.json", "render.yaml")
_SHA = re.compile(r"[0-9a-f]{7,40}")


def expected_version(root: Path = ROOT, ref: str = "HEAD") -> str:
    if ref == "HEAD":
        raw = (root / "RELEASE_STATUS.json").read_text(encoding="utf-8")
    else:
        if not re.fullmatch(r"[a-f0-9]{40}", ref):
            raise ValueError("full expected commit SHA required")
        result = _git(root, "show", ref + ":RELEASE_STATUS.json")
        if result is None or result.returncode:
            raise ValueError("expected release status unavailable")
        raw = result.stdout
    return json.loads(raw)["components"]["public_api"]


def fetch_health(base: str, attempts: int = 4, timeout: float = 60.0, wait: float = 15.0) -> dict:
    url = base.rstrip("/") + "/healthz"
    last = None
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "meteoportinatx-parity-check"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            last = exc
            if i + 1 < attempts:
                time.sleep(wait)
    raise RuntimeError(f"backend sin respuesta en {url}: {type(last).__name__}")


def compare(health: dict, expected: str) -> tuple[bool, str]:
    got = health.get("version") if isinstance(health, dict) else None
    if got == expected:
        return True, f"PARIDAD OK: backend {got} = RELEASE_STATUS public_api {expected}"
    return False, f"SIN PARIDAD: backend sirve {got!r}, el repositorio declara public_api {expected!r}; redespliega Render a mano"


def _git(root: Path, *args: str):
    try:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None


def last_backend_change(root: Path = ROOT, ref: str = "HEAD") -> str | None:
    shallow = _git(root, "rev-parse", "--is-shallow-repository")
    if shallow is None or shallow.returncode != 0 or shallow.stdout.strip() != "false":
        return None  # en un clon superficial `git log -- rutas` señalaría el commit injertado
    r = _git(root, "log", "-1", "--format=%H", ref, "--", *BACKEND_PATHS)
    if r is None or r.returncode != 0:
        return None
    return r.stdout.strip() or None


def is_ancestor(old: str, new: str, root: Path = ROOT) -> bool | None:
    """True si `old` es `new` o un antecesor suyo; None si git no conoce `new` (o no hay git)."""
    known = _git(root, "cat-file", "-e", f"{new}^{{commit}}")
    if known is None or known.returncode != 0:
        return None
    r = _git(root, "merge-base", "--is-ancestor", old, new)
    return None if r is None or r.returncode not in (0, 1) else r.returncode == 0


def compare_commit(health: dict, last_change: str | None, root: Path = ROOT) -> tuple[bool, str]:
    got = health.get("commit") if isinstance(health, dict) else None
    if not isinstance(got, str) or not _SHA.fullmatch(got):
        return False, ("SIN PARIDAD DE CÓDIGO: commit desconocido (/healthz no informa RENDER_GIT_COMMIT); "
                       "no se puede descartar que Render vaya por detrás: redespliega Render a mano")
    if not last_change:
        return False, "COMMIT NO VERIFICABLE: sin historial git del repositorio (usa fetch-depth: 0)"
    ancestor = is_ancestor(last_change, got, root)
    if ancestor is None:
        return False, (f"COMMIT NO VERIFICABLE: el backend sirve {got[:12]}, que no está en el historial local; "
                       "comprueba la rama desplegada y redespliega Render desde main")
    if ancestor:
        return True, f"PARIDAD DE CÓDIGO OK: backend {got[:12]} incluye el último cambio del backend {last_change[:12]}"
    return False, (f"SIN PARIDAD DE CÓDIGO: backend {got[:12]} va por detrás del último cambio del backend "
                   f"{last_change[:12]}; redespliega Render a mano")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--backend", default=os.environ.get("METEO_BACKEND_URL") or DEFAULT_BACKEND)
    ap.add_argument("--ref", default="HEAD", help="rama o commit de referencia (por defecto, el checkout)")
    args = ap.parse_args(argv)
    try:
        expected = expected_version(ROOT, ref=args.ref)
        health = fetch_health(args.backend)
    except (RuntimeError, ValueError, OSError, KeyError) as exc:
        ok, msg = False, str(exc)
    else:
        ok_v, msg_v = compare(health, expected)
        ok_c, msg_c = compare_commit(health, last_backend_change(ROOT, args.ref), ROOT)
        ok, msg = ok_v and ok_c, msg_v + "\n" + msg_c
    print(msg)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
