#!/usr/bin/env python3
"""DATA-PERSIST v2: almacenamiento desacoplado de la captura (local, Google Drive y repositorio privado).

La captura (`archive_snapshot.py`) produce instantáneas en disco y la verificación (`archive_verify.py`) las
comprueba. Este módulo solo **transporta** instantáneas íntegras a un backend y comprueba lo subido. SEPI, GEO y
NWP no cambian si cambia el proveedor.

    python scripts/archive_store.py push    --backend local  --dest /ruta/archivo  --root snapshots --snapshot 2026/12/01/0653Z
    python scripts/archive_store.py push    --backend gdrive --root snapshots --snapshot 2026/12/01/0653Z
    python scripts/archive_store.py quota   --backend gdrive
    python scripts/archive_store.py restore --backend gdrive --snapshot 2026/12/01/0653Z --dest /ruta/vacía

**Google Drive** (OAuth con alcance mínimo `drive.file`: solo ve los ficheros que crea esta aplicación):
- credenciales del titular en variables de entorno, nunca en el repositorio: `GDRIVE_CLIENT_ID`,
  `GDRIVE_CLIENT_SECRET`, `GDRIVE_REFRESH_TOKEN` y `GDRIVE_FOLDER_ID` (carpeta raíz creada por la aplicación);
- subida reanudable por trozos de 8 MiB; el estado de la sesión se guarda para reanudar tras un corte;
- verificación tras cada subida: Drive devuelve `sha256Checksum` y `size`, que deben coincidir con el manifiesto;
- **nunca sobrescribe**: si el fichero ya existe con el mismo SHA-256, se omite; si existe con otro, es un
  conflicto y se detiene;
- el manifiesto se sube **el último**, así que una instantánea sin manifiesto en Drive está incompleta.

Sin credenciales, `gdrive` no hace ninguna petición. Ninguna transferencia está activa por defecto.

CLOUD-03 (operación): `latest` (última instantánea completa), `pull-manifest` (ancla para encadenar en un disco
vacío), `selftest` (prueba real de subida y restauración en `pruebas/`), `quota --minimo-bytes`, el backend
`simulacion` (dry-run sin red ni credenciales) y `gdrive-auth` (obtener el refresh token en tu máquina con PKCE y
redirección a 127.0.0.1). Workflows: `archive-gdrive.yml` y `archive-gdrive-verify.yml` (docs/DATA-PERSIST.md §7).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
import time
from datetime import date, datetime, timezone
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

MANIFEST = "manifest.json"
CHUNK = 8 * 1024 * 1024                      # múltiplo de 256 KiB, como exige Drive
FOLDER = "application/vnd.google-apps.folder"
SCOPE = "https://www.googleapis.com/auth/drive.file"
# Retención por tipo de dato (prefijo dentro de la instantánea): días o None (indefinido). Solo es un PLAN:
# nunca se borra nada sin `retention --aplicar` y sin que el titular lo haya pedido.
RETENTION_DAYS = {"portinatx/radar.json.gz": 400, "pirineo/grid.json.gz": 400}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Conflict(RuntimeError):
    """El destino ya tiene ese fichero con otro contenido: no se sobrescribe."""


class LocalStore:
    """Backend de disco (desarrollo y análisis). Mismo contrato que GDriveStore."""

    name = "local"

    def __init__(self, root):
        self.root = Path(root)

    def stat(self, rel):
        f = self.root / rel
        if not f.is_file():
            return None
        data = f.read_bytes()
        return {"sha256": sha256(data), "size": len(data)}

    def put(self, rel, data: bytes):
        have = self.stat(rel)
        if have:
            if have["sha256"] != sha256(data):
                raise Conflict(f"{rel}: ya existe con otro contenido")
            return "omitido"
        f = self.root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f.name + ".part")
        tmp.write_bytes(data)
        tmp.rename(f)
        return "subido"

    def get(self, rel) -> bytes:
        return (self.root / rel).read_bytes()

    def list(self, rel_dir):
        d = self.root / rel_dir if rel_dir else self.root
        return sorted(x.name for x in d.iterdir() if not x.name.endswith(".part")) if d.is_dir() else []

    def quota(self):
        st = os.statvfs(self.root) if self.root.exists() else None
        return None if st is None else {"libre_bytes": st.f_bavail * st.f_frsize, "limite_bytes": st.f_blocks * st.f_frsize}


def _http(method, url, headers=None, body=None):
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read()


class GDriveStore:
    """Google Drive v3 con OAuth (refresh token) y subida reanudable. `http` es inyectable para las pruebas."""

    name = "gdrive"
    API = "https://www.googleapis.com/drive/v3"
    UPLOAD = "https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&fields=id,size,sha256Checksum"

    def __init__(self, env=None, http=None, state_dir=None, sleep=time.sleep):
        env = env if env is not None else os.environ
        need = ("GDRIVE_CLIENT_ID", "GDRIVE_CLIENT_SECRET", "GDRIVE_REFRESH_TOKEN", "GDRIVE_FOLDER_ID")
        missing = [k for k in need if not env.get(k)]
        if missing:
            raise PermissionError("faltan credenciales de Google Drive: " + ", ".join(missing))
        self._cred = {k: env[k] for k in need}
        self.http = http or _http
        self.sleep = sleep
        self.state_dir = Path(state_dir or Path.home() / ".cache" / "meteoportinatx" / "gdrive-sesiones")
        self._token, self._token_exp, self._ids = None, 0.0, {"": env["GDRIVE_FOLDER_ID"]}

    # --- autenticación -------------------------------------------------------------------------------------
    def _auth(self):
        if self._token and time.time() < self._token_exp - 60:
            return {"Authorization": "Bearer " + self._token}
        body = urllib.parse.urlencode({"grant_type": "refresh_token", "client_id": self._cred["GDRIVE_CLIENT_ID"],
                                       "client_secret": self._cred["GDRIVE_CLIENT_SECRET"],
                                       "refresh_token": self._cred["GDRIVE_REFRESH_TOKEN"]}).encode()
        st, _, raw = self.http("POST", "https://oauth2.googleapis.com/token",
                               {"Content-Type": "application/x-www-form-urlencoded"}, body)
        if st != 200:
            raise PermissionError(f"OAuth rechazado (HTTP {st})")   # nunca se imprime el cuerpo ni el token
        tok = json.loads(raw)
        self._token, self._token_exp = tok["access_token"], time.time() + float(tok.get("expires_in", 3600))
        return {"Authorization": "Bearer " + self._token}

    def _json(self, method, url, body=None, extra=None):
        headers = {**self._auth(), **(extra or {})}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json; charset=UTF-8"
        for attempt in range(4):
            st, hd, raw = self.http(method, url, headers, data)
            if st in (429, 500, 502, 503, 504) and attempt < 3:
                self.sleep(2 ** attempt)
                continue
            return st, hd, raw
        return st, hd, raw

    # --- carpetas ------------------------------------------------------------------------------------------
    def _child(self, parent, name, folder=False):
        q = (f"'{parent}' in parents and name = '{name.replace(chr(92), chr(92) * 2).replace(chr(39), chr(92) + chr(39))}'"
             " and trashed = false" + (f" and mimeType = '{FOLDER}'" if folder else ""))
        url = f"{self.API}/files?" + urllib.parse.urlencode({"q": q, "fields": "files(id,name,size,sha256Checksum)",
                                                              "spaces": "drive"})
        st, _, raw = self._json("GET", url)
        if st != 200:
            raise RuntimeError(f"Drive: búsqueda fallida (HTTP {st})")
        files = json.loads(raw).get("files", [])
        if len(files) > 1:
            raise Conflict(f"{name}: duplicado en Drive; revisión manual")
        return files[0] if files else None

    def _folder(self, rel_dir, create):
        if rel_dir in self._ids:
            return self._ids[rel_dir]
        parent_rel, _, name = rel_dir.rpartition("/")
        parent = self._folder(parent_rel, create)
        if parent is None:
            return None
        found = self._child(parent, name, folder=True)
        if found is None:
            if not create:
                return None
            st, _, raw = self._json("POST", f"{self.API}/files?fields=id", {"name": name, "mimeType": FOLDER, "parents": [parent]})
            if st not in (200, 201):
                raise RuntimeError(f"Drive: no se pudo crear la carpeta (HTTP {st})")
            found = json.loads(raw)
        self._ids[rel_dir] = found["id"]
        return found["id"]

    # --- contrato común ------------------------------------------------------------------------------------
    def stat(self, rel):
        d, _, name = rel.rpartition("/")
        parent = self._folder(d, create=False)
        f = self._child(parent, name) if parent else None
        if not f:
            return None
        return {"sha256": f.get("sha256Checksum"), "size": int(f.get("size", -1)), "id": f["id"]}

    def put(self, rel, data: bytes):
        have = self.stat(rel)
        digest = sha256(data)
        if have:
            if have["sha256"] != digest:
                raise Conflict(f"{rel}: ya existe en Drive con otro contenido")
            return "omitido"
        d, _, name = rel.rpartition("/")
        parent = self._folder(d, create=True)
        result = self._resumable(rel, name, parent, data, digest)
        if result.get("sha256Checksum") != digest or int(result.get("size", -1)) != len(data):
            raise RuntimeError(f"{rel}: verificación tras la subida fallida (SHA-256 o tamaño)")
        return "subido"

    def _session_file(self, digest):
        return self.state_dir / f"{digest}.json"

    def _resumable(self, rel, name, parent, data, digest):
        total = len(data)
        sess_f = self._session_file(digest)
        url, offset = None, 0
        if sess_f.is_file():                                   # reanudar una subida interrumpida
            url = json.loads(sess_f.read_text())["url"]
            st, hd, raw = self.http("PUT", url, {**self._auth(), "Content-Range": f"bytes */{total}", "Content-Length": "0"}, b"")
            if st in (200, 201):
                sess_f.unlink()
                return json.loads(raw)
            if st == 308:
                rng = {k.lower(): v for k, v in hd.items()}.get("range")
                offset = int(rng.split("-")[1]) + 1 if rng else 0
            else:
                url = None                                     # sesión caducada: se empieza de nuevo
        if url is None:
            st, hd, _ = self._json("POST", self.UPLOAD, {"name": name, "parents": [parent]},
                                   {"X-Upload-Content-Length": str(total), "X-Upload-Content-Type": "application/octet-stream"})
            loc = {k.lower(): v for k, v in hd.items()}.get("location")
            if st != 200 or not loc:
                raise RuntimeError(f"Drive: no se pudo iniciar la subida de {rel} (HTTP {st})")
            url, offset = loc, 0
            self.state_dir.mkdir(parents=True, exist_ok=True)
            sess_f.write_text(json.dumps({"url": url, "rel": rel}))
        while True:
            end = min(offset + CHUNK, total) - 1
            chunk = data[offset:end + 1]
            st, hd, raw = self.http("PUT", url, {**self._auth(), "Content-Length": str(len(chunk)),
                                                 "Content-Range": f"bytes {offset}-{end}/{total}" if total else f"bytes */{total}"}, chunk)
            if st in (200, 201):
                sess_f.unlink(missing_ok=True)
                return json.loads(raw)
            if st == 308:
                rng = {k.lower(): v for k, v in hd.items()}.get("range")
                offset = int(rng.split("-")[1]) + 1 if rng else 0
                continue
            raise RuntimeError(f"Drive: subida interrumpida de {rel} (HTTP {st}); se reanudará en la próxima ejecución")

    def get(self, rel) -> bytes:
        s = self.stat(rel)
        if not s:
            raise FileNotFoundError(rel)
        st, _, raw = self._json("GET", f"{self.API}/files/{s['id']}?alt=media")
        if st != 200:
            raise RuntimeError(f"Drive: descarga fallida (HTTP {st})")
        return raw

    def list(self, rel_dir):
        """Nombres de los hijos de una carpeta (paginado). Carpeta inexistente: lista vacía."""
        parent = self._folder(rel_dir, create=False)
        if parent is None:
            return []
        names, token = [], None
        while True:
            params = {"q": f"'{parent}' in parents and trashed = false", "fields": "nextPageToken,files(name)",
                      "spaces": "drive", "pageSize": "1000"}
            if token:
                params["pageToken"] = token
            st, _, raw = self._json("GET", f"{self.API}/files?" + urllib.parse.urlencode(params))
            if st != 200:
                raise RuntimeError(f"Drive: listado fallido (HTTP {st})")
            body = json.loads(raw)
            names += [f["name"] for f in body.get("files", [])]
            token = body.get("nextPageToken")
            if not token:
                return sorted(names)

    def create_root(self, name="MeteoPortinatx-archivo"):
        """Crea la carpeta raíz en «Mi unidad» (con drive.file, la aplicación solo ve lo que crea)."""
        st, _, raw = self._json("POST", f"{self.API}/files?fields=id", {"name": name, "mimeType": FOLDER, "parents": ["root"]})
        if st not in (200, 201):
            raise RuntimeError(f"Drive: no se pudo crear la carpeta raíz (HTTP {st})")
        return json.loads(raw)["id"]

    def quota(self):
        st, _, raw = self._json("GET", f"{self.API}/about?fields=storageQuota")
        if st != 200:
            return None
        q = json.loads(raw).get("storageQuota", {})
        limit = int(q["limit"]) if q.get("limit") else None
        usage = int(q.get("usage", 0))
        return {"limite_bytes": limit, "uso_bytes": usage, "libre_bytes": None if limit is None else limit - usage}


def push_snapshot(store, root, snapshot, min_free_bytes=0):
    """Sube una instantánea ya verificada en local: datos primero, manifiesto el último. Comprueba la cuota."""
    sdir = Path(root) / snapshot
    man_raw = (sdir / MANIFEST).read_bytes()
    man = json.loads(man_raw)
    files = {n: i for n, i in man["ficheros"].items() if i.get("estado") != "AUSENTE"}
    need = sum(i["bytes"] for i in files.values()) + len(man_raw)
    q = store.quota()
    if q and q.get("libre_bytes") is not None and q["libre_bytes"] - need < min_free_bytes:
        raise RuntimeError(f"cuota insuficiente: libres {q['libre_bytes']} B, hacen falta {need} B + margen")
    report = {}
    for name, info in files.items():
        data = (sdir / name).read_bytes()
        if sha256(data) != info["sha256"]:
            raise RuntimeError(f"{name}: el fichero local no coincide con su manifiesto; no se sube")
        report[name] = store.put(f"snapshots/{snapshot}/{name}", data)
    report[MANIFEST] = store.put(f"snapshots/{snapshot}/{MANIFEST}", man_raw)
    return {"backend": store.name, "instantanea": snapshot, "ficheros": report, "bytes": need, "cuota": q}


def restore_snapshot(store, snapshot, dest):
    """Descarga una instantánea y la deja en el formato que lee `archive_verify.py`; verifica cada SHA-256."""
    dest = Path(dest) / snapshot
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f"no se sobrescribe {dest}")
    man_raw = store.get(f"snapshots/{snapshot}/{MANIFEST}")
    man = json.loads(man_raw)
    for name, info in man["ficheros"].items():
        if info.get("estado") == "AUSENTE":
            continue
        data = store.get(f"snapshots/{snapshot}/{name}")
        if sha256(data) != info["sha256"]:
            raise RuntimeError(f"{name}: SHA-256 descargado distinto del manifiesto")
        f = dest / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
    (dest / MANIFEST).write_bytes(man_raw)
    return {"restaurada": str(dest), "ficheros": len(man["ficheros"])}


class DryRunStore:
    """Simulación sin red ni credenciales: registra qué se subiría. Nunca escribe nada."""

    name = "simulacion"

    def __init__(self):
        self.planned = []

    def stat(self, rel):
        return None

    def put(self, rel, data: bytes):
        self.planned.append({"ruta": rel, "bytes": len(data), "sha256": sha256(data)})
        return "simulado"

    def get(self, rel):
        raise FileNotFoundError(f"{rel}: la simulación no guarda datos")

    def list(self, rel_dir):
        return []

    def quota(self):
        return None


def latest_snapshot(store):
    """Instantánea completa más reciente (la que ya tiene manifiesto) o None. Recorre AAAA/MM/DD/HHMMZ."""
    def desc(rel):
        return sorted(store.list(rel), reverse=True)
    for y in desc("snapshots"):
        for m in desc(f"snapshots/{y}"):
            for d in desc(f"snapshots/{y}/{m}"):
                for hm in desc(f"snapshots/{y}/{m}/{d}"):
                    snap = f"{y}/{m}/{d}/{hm}"
                    if store.stat(f"snapshots/{snap}/{MANIFEST}"):
                        return snap
    return None


def pull_manifest(store, snapshot, root):
    """Trae solo el manifiesto de una instantánea, para encadenar la siguiente captura en un disco vacío."""
    out = Path(root) / snapshot / MANIFEST
    if out.exists():
        raise SystemExit(f"no se sobrescribe {out}")
    data = store.get(f"snapshots/{snapshot}/{MANIFEST}")
    json.loads(data)                                  # debe ser JSON válido
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return {"manifiesto": str(out), "sha256": sha256(data)}


def selftest(store, now=None):
    """Prueba real de subida y restauración con un objeto pequeño y único en `pruebas/`. No toca `snapshots/`."""
    now = now or datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    data = json.dumps({"prueba": "meteoportinatx", "utc": stamp, "relleno": os.urandom(16).hex()}).encode()
    rel = f"pruebas/{stamp}.json"
    up = store.put(rel, data)
    back = store.get(rel)
    ok = up in ("subido", "omitido") and sha256(back) == sha256(data)
    return {"ruta": rel, "subida": up, "restaurado_identico": ok, "bytes": len(data)}


def check_quota(q, min_free):
    """None si no se sabe (UNKNOWN, no se da por buena); True/False si se conoce."""
    if not q or q.get("libre_bytes") is None:
        return None
    return q["libre_bytes"] >= min_free


# --- inicialización OAuth simplificada (solo en la máquina del titular) ----------------------------------
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"


def pkce_pair():
    verifier = base64.urlsafe_b64encode(os.urandom(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def oauth_url(client_id, redirect_uri, challenge, state):
    return AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent", "code_challenge": challenge,
        "code_challenge_method": "S256", "state": state})


def exchange_code(http, client_id, client_secret, code, verifier, redirect_uri):
    body = urllib.parse.urlencode({"grant_type": "authorization_code", "code": code, "client_id": client_id,
                                   "client_secret": client_secret, "code_verifier": verifier,
                                   "redirect_uri": redirect_uri}).encode()
    st, _, raw = http("POST", TOKEN_URL, {"Content-Type": "application/x-www-form-urlencoded"}, body)
    if st != 200:
        raise PermissionError(f"intercambio OAuth rechazado (HTTP {st})")
    tok = json.loads(raw)
    if SCOPE not in tok.get("scope", "").split():
        raise PermissionError("el token no tiene el alcance drive.file")
    if not tok.get("refresh_token"):
        raise PermissionError("Google no devolvió refresh_token; revoca el acceso previo y repite")
    return tok["refresh_token"]


def gdrive_auth(env=None, http=None, opener=None, timeout=300):
    """Flujo de escritorio con redirección local (127.0.0.1) y PKCE. Devuelve el refresh token."""
    import http.server as hs
    import secrets
    import webbrowser
    env = env if env is not None else os.environ
    cid, csec = env.get("GDRIVE_CLIENT_ID"), env.get("GDRIVE_CLIENT_SECRET")
    if not cid or not csec:
        raise PermissionError("define GDRIVE_CLIENT_ID y GDRIVE_CLIENT_SECRET en el entorno")
    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(24)
    got = {}

    class H(hs.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("Autorización recibida. Puedes cerrar esta pestaña.".encode())

        def log_message(self, *a):
            pass

    srv = hs.HTTPServer(("127.0.0.1", 0), H)
    srv.timeout = timeout
    redirect = f"http://127.0.0.1:{srv.server_port}/"
    url = oauth_url(cid, redirect, challenge, state)
    print("Abre esta dirección si el navegador no se abre solo:\n" + url, file=sys.stderr)
    (opener or webbrowser.open)(url)
    srv.handle_request()
    srv.server_close()
    if got.get("state") != state:
        raise PermissionError("estado OAuth distinto; se aborta")
    if "code" not in got:
        raise PermissionError("autorización denegada o caducada: " + got.get("error", "sin código"))
    return exchange_code(http or _http, cid, csec, got["code"], verifier, redirect)


def retention_plan(snapshots, today, policy=None):
    """Qué ficheros podrían retirarse por antigüedad (solo plan). snapshots: [(AAAA/MM/DD/HHMMZ, [ficheros])]."""
    policy = RETENTION_DAYS if policy is None else policy
    plan = []
    for snap, names in snapshots:
        y, m, d = (int(x) for x in snap.split("/")[:3])
        age = (today - date(y, m, d)).days
        for n in names:
            days = policy.get(n)
            if days is not None and age > days:
                plan.append({"instantanea": snap, "fichero": n, "edad_dias": age, "retencion_dias": days})
    return plan


def make_store(backend, dest=None):
    if backend == "local":
        if not dest:
            raise SystemExit("--dest es obligatorio con el backend local")
        return LocalStore(dest)
    if backend == "gdrive":
        return GDriveStore()
    if backend == "simulacion":
        return DryRunStore()
    raise SystemExit("backend desconocido (local, gdrive, simulacion); el repositorio privado sigue en archive.yml")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("gdrive-init", help="crea la carpeta raíz en Drive e imprime su id (GDRIVE_FOLDER_ID)")
    sub.add_parser("gdrive-auth", help="obtiene el refresh token en tu máquina (navegador + 127.0.0.1, PKCE)")
    for name in ("push", "quota", "restore", "latest", "pull-manifest", "selftest"):
        p = sub.add_parser(name)
        p.add_argument("--backend", required=True, choices=("local", "gdrive", "simulacion"))
        p.add_argument("--dest")
        if name == "push":
            p.add_argument("--root", required=True)
            p.add_argument("--snapshot", required=True)
            p.add_argument("--margen-bytes", type=int, default=1_000_000_000)
        if name in ("restore", "pull-manifest"):
            p.add_argument("--snapshot", required=True)
            p.add_argument("--salida", required=True)
        if name == "quota":
            p.add_argument("--minimo-bytes", type=int, default=None,
                           help="sale con código 2 si el espacio libre es menor (y 3 si no se puede saber)")
    a = ap.parse_args(argv)
    if a.cmd == "gdrive-init":
        env = {**os.environ, "GDRIVE_FOLDER_ID": os.environ.get("GDRIVE_FOLDER_ID") or "root"}
        print(GDriveStore(env=env).create_root())
        return 0
    if a.cmd == "gdrive-auth":
        token = gdrive_auth()
        print("Refresh token obtenido. Guárdalo SOLO como secreto (no lo pegues en chats, issues ni commits):",
              file=sys.stderr)
        print("  gh secret set GDRIVE_REFRESH_TOKEN   # y pega el valor cuando lo pida", file=sys.stderr)
        print(token)
        return 0
    store = make_store(a.backend, a.dest)
    if a.cmd == "quota":
        q = store.quota()
        print(json.dumps(q, ensure_ascii=False))
        if a.minimo_bytes is not None:
            ok = check_quota(q, a.minimo_bytes)
            return 3 if ok is None else (0 if ok else 2)
    elif a.cmd == "push":
        print(json.dumps(push_snapshot(store, a.root, a.snapshot, a.margen_bytes), ensure_ascii=False))
    elif a.cmd == "latest":
        print(latest_snapshot(store) or "")
    elif a.cmd == "pull-manifest":
        print(json.dumps(pull_manifest(store, a.snapshot, a.salida), ensure_ascii=False))
    elif a.cmd == "selftest":
        r = selftest(store)
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r["restaurado_identico"] else 1
    else:
        print(json.dumps(restore_snapshot(store, a.snapshot, a.salida), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

