#!/usr/bin/env python3
"""Procedimiento ÚNICO de Google Drive para DATA-PERSIST: activar, comprobar y restaurar (en la máquina del titular).

    python scripts/drive_setup.py activar    --cliente ~/Descargas/client_secret_XXXX.json
    python scripts/drive_setup.py comprobar
    python scripts/drive_setup.py restaurar  --snapshot ultima --destino /ruta/vacía

`activar` hace, en orden, y se detiene en el primer fallo:
1. lee el cliente OAuth del JSON descargado de Google Cloud («Aplicación de escritorio»); nada se copia a mano;
2. abre el navegador para autorizar SOLO el alcance `drive.file` (PKCE, redirección a 127.0.0.1);
3. crea la carpeta «MeteoPortinatx-archivo» (o usa `GDRIVE_FOLDER_ID` si ya existe);
4. **prueba real local**: sube un objeto pequeño a `pruebas/`, lo descarga y compara el SHA-256;
5. guarda las cuatro credenciales en `~/.config/meteoportinatx/gdrive.env` (permisos 600) para `comprobar` y
   `restaurar`;
6. las guarda como secretos del repositorio con `gh secret set` (el valor va por la entrada estándar, nunca por
   argumentos ni por pantalla);
7. lanza `archive-gdrive.yml` en modo `prueba` y espera su resultado: la **prueba real en GitHub**;
8. **solo si pasas `--activar-archivo`** y la prueba de GitHub ha pasado, define `GDRIVE_ARCHIVE=activo`.
   `--activar-captura` hace lo mismo con `NWP_CAPTURE` (requiere el archivo activo).
Sin esas banderas, nada queda activado: el script imprime el comando exacto para hacerlo después.

Nunca imprime el secreto del cliente ni el token. `--sin-github` se detiene tras el paso 5.
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive_store as st  # noqa: E402

REPO = "bionic0x/meteoportinatx"
ENV_FILE = Path.home() / ".config" / "meteoportinatx" / "gdrive.env"
KEYS = ("GDRIVE_CLIENT_ID", "GDRIVE_CLIENT_SECRET", "GDRIVE_REFRESH_TOKEN", "GDRIVE_FOLDER_ID")


def read_client(path) -> dict:
    """JSON de Google Cloud: {"installed": {...}} (escritorio). Un cliente «web» se rechaza: no admite 127.0.0.1."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if "installed" not in data:
        raise SystemExit("el JSON no es de un cliente «Aplicación de escritorio» (falta «installed»); crea ese tipo")
    c = data["installed"]
    if not c.get("client_id") or not c.get("client_secret"):
        raise SystemExit("el JSON del cliente no trae client_id y client_secret")
    return {"GDRIVE_CLIENT_ID": c["client_id"], "GDRIVE_CLIENT_SECRET": c["client_secret"]}


def write_env(values: dict, path: Path = ENV_FILE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        for k in KEYS:
            f.write(f"{k}={values[k]}\n")
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    return path


def read_env(path: Path = ENV_FILE) -> dict:
    vals = dict(os.environ)
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            if k in KEYS and v:
                vals.setdefault(k, v)
    missing = [k for k in KEYS if not vals.get(k)]
    if missing:
        raise SystemExit("faltan credenciales (" + ", ".join(missing) + "); ejecuta primero `activar`")
    return {k: vals[k] for k in KEYS}


def gh(args, run=subprocess.run, stdin=None):
    r = run(["gh", *args], input=stdin, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"gh {' '.join(args[:2])} falló: {(r.stderr or '').strip()[:200]}")
    return r.stdout


def push_secrets(values: dict, repo: str, run=subprocess.run):
    for k in KEYS:
        gh(["secret", "set", k, "--repo", repo], run=run, stdin=values[k])   # valor por stdin, nunca en argv


def github_test(repo: str, run=subprocess.run, sleep=time.sleep, timeout_s=1200) -> bool:
    """Lanza la prueba real en GitHub y espera. True solo si termina con éxito."""
    before = gh(["run", "list", "--repo", repo, "--workflow", "archive-gdrive.yml", "--limit", "1",
                 "--json", "databaseId", "--jq", ".[0].databaseId // 0"], run=run).strip()
    gh(["workflow", "run", "archive-gdrive.yml", "--repo", repo, "-f", "modo=prueba"], run=run)
    waited = 0
    while waited < timeout_s:
        sleep(15)
        waited += 15
        out = gh(["run", "list", "--repo", repo, "--workflow", "archive-gdrive.yml", "--limit", "1",
                  "--json", "databaseId,status,conclusion"], run=run)
        runs = json.loads(out or "[]")
        if not runs or str(runs[0]["databaseId"]) == before:
            continue
        if runs[0]["status"] == "completed":
            return runs[0]["conclusion"] == "success"
    return False


def activar(a, auth=st.gdrive_auth, make_store=None, run=subprocess.run, sleep=time.sleep, env_file=ENV_FILE) -> int:
    client = read_client(a.cliente)
    print("1/8 cliente OAuth leído (escritorio).")
    print("2/8 abriendo el navegador para autorizar «drive.file»…")
    refresh = auth(env=client)
    vals = {**client, "GDRIVE_REFRESH_TOKEN": refresh}
    folder = os.environ.get("GDRIVE_FOLDER_ID")
    make_store = make_store or (lambda env: st.GDriveStore(env=env))
    if not folder:
        folder = make_store({**vals, "GDRIVE_FOLDER_ID": "root"}).create_root()
        print("3/8 carpeta «MeteoPortinatx-archivo» creada.")
    else:
        print("3/8 carpeta existente (GDRIVE_FOLDER_ID).")
    vals["GDRIVE_FOLDER_ID"] = folder
    r = st.selftest(make_store(vals))
    if not r["restaurado_identico"]:
        raise SystemExit("4/8 la prueba local de subida y restauración FALLÓ; no se guarda nada")
    print(f"4/8 prueba real local superada ({r['ruta']}, SHA-256 idéntico).")
    print(f"5/8 credenciales guardadas en {write_env(vals, env_file)} (permisos 600).")
    if a.sin_github:
        print("Parado antes de GitHub (--sin-github). Nada activado.")
        return 0
    push_secrets(vals, a.repo, run=run)
    print("6/8 cuatro secretos guardados en GitHub (valores por entrada estándar).")
    print("7/8 lanzando la prueba real en GitHub (archive-gdrive.yml, modo prueba)…")
    if not github_test(a.repo, run=run, sleep=sleep):
        raise SystemExit("7/8 la prueba en GitHub no terminó con éxito; GDRIVE_ARCHIVE NO se activa")
    print("7/8 prueba real en GitHub superada.")
    if a.activar_archivo:
        gh(["variable", "set", "GDRIVE_ARCHIVE", "--repo", a.repo, "--body", "activo"], run=run)
        print("8/8 GDRIVE_ARCHIVE=activo: archivo cada 6 h y restauración semanal en marcha.")
        if a.activar_captura:
            gh(["variable", "set", "NWP_CAPTURE", "--repo", a.repo, "--body", "activo"], run=run)
            print("    NWP_CAPTURE=activo: captura prospectiva cada 6 h.")
    else:
        print(f"8/8 nada activado. Para activar: gh variable set GDRIVE_ARCHIVE --repo {a.repo} --body activo")
    return 0


def comprobar(a, run=subprocess.run, make_store=None) -> int:
    vals = read_env()
    store = (make_store or (lambda env: st.GDriveStore(env=env)))(vals)
    q = store.quota()
    print("Drive: cuota", "desconocida" if not q else f"{(q.get('libre_bytes') or 0) / 1e9:.1f} GB libres")
    print("Drive: última instantánea completa:", st.latest_snapshot(store) or "ninguna")
    if not a.sin_github:
        names = gh(["secret", "list", "--repo", a.repo, "--json", "name", "--jq", ".[].name"], run=run).split()
        print("GitHub: secretos presentes:", ", ".join(k for k in KEYS if k in names) or "ninguno",
              "| faltan:", ", ".join(k for k in KEYS if k not in names) or "ninguno")
        varz = gh(["variable", "list", "--repo", a.repo, "--json", "name,value"], run=run)
        v = {x["name"]: x["value"] for x in json.loads(varz or "[]")}
        print("GitHub: GDRIVE_ARCHIVE =", v.get("GDRIVE_ARCHIVE", "(no definida)"),
              "| NWP_CAPTURE =", v.get("NWP_CAPTURE", "(no definida)"))
        for wf in ("archive-gdrive.yml", "archive-gdrive-verify.yml", "nwp-capture.yml"):
            out = gh(["run", "list", "--repo", a.repo, "--workflow", wf, "--limit", "1",
                      "--json", "conclusion,createdAt"], run=run)
            last = (json.loads(out or "[]") or [{}])[0]
            print(f"GitHub: {wf}: {last.get('conclusion') or 'sin ejecuciones'} {last.get('createdAt', '')}")
    return 0


def restaurar(a, make_store=None) -> int:
    import archive_verify as ver
    vals = read_env()
    store = (make_store or (lambda env: st.GDriveStore(env=env)))(vals)
    snap = st.latest_snapshot(store) if a.snapshot == "ultima" else a.snapshot
    if not snap:
        raise SystemExit("no hay ninguna instantánea completa en Drive")
    raw = Path(a.destino) / "archivo"
    st.restore_snapshot(store, snap, raw)
    rep = ver.verify(raw, last=1)
    if not rep["integro"]:
        raise SystemExit("restaurada pero NO íntegra: " + "; ".join(rep["errores"][:3]))
    res = ver.restore(raw, snap, Path(a.destino) / "datos")
    print(f"{snap}: restaurada y verificada; {len(res['restaurados'])} ficheros en {Path(a.destino) / 'datos'}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=REPO)
    ap.add_argument("--sin-github", action="store_true", help="no tocar GitHub (secretos, workflows, variables)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("activar")
    p.add_argument("--cliente", required=True, help="JSON del cliente OAuth «Aplicación de escritorio»")
    p.add_argument("--activar-archivo", action="store_true", help="definir GDRIVE_ARCHIVE=activo si la prueba pasa")
    p.add_argument("--activar-captura", action="store_true", help="además NWP_CAPTURE=activo (exige --activar-archivo)")
    sub.add_parser("comprobar")
    r = sub.add_parser("restaurar")
    r.add_argument("--snapshot", default="ultima")
    r.add_argument("--destino", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "activar":
        if a.activar_captura and not a.activar_archivo:
            raise SystemExit("--activar-captura exige --activar-archivo")
        return activar(a)
    return comprobar(a) if a.cmd == "comprobar" else restaurar(a)


if __name__ == "__main__":
    sys.exit(main())
