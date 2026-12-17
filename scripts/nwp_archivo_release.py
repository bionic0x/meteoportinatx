#!/usr/bin/env python3
"""Fase 0: archivo de capturas NWP-05 en Releases de GitHub, sin credenciales propias (token de Actions).

    python scripts/nwp_archivo_release.py empaquetar --root work/capturas --out work/paquete
    python scripts/nwp_archivo_release.py publicar   --dir work/paquete [--repo owner/name]
    python scripts/nwp_archivo_release.py verificar  --tar X.tar.gz --manifiesto X.manifest.json
    python scripts/nwp_archivo_release.py recuperar  --dest work/recuperado [--desde AAAAMMDD] [--ultimas N]

Por cada ejecución de captura:
- `captura-<UTC>.tar.gz`: el árbol de `work/capturas` (pistas, modelos e índice) en un tar **determinista**
  (orden fijo, mtime/uid/gid a 0), de modo que la misma captura produce siempre los mismos bytes;
- `captura-<UTC>.manifest.json`: SHA-256 del tar y de cada fichero, copiado del índice de la captura.

Ambos se publican como *assets* de la release mensual `archivo-nwp-AAAA-MM` (prerelease, nunca «latest»).
**Nunca se reemplaza un asset:** si ya existe con el mismo SHA-256 (campo `digest` de GitHub) se omite; con otro
contenido es un conflicto y el proceso termina con error. No entra en el historial git ni en los clones.

`recuperar` hace el camino inverso para NWP-EVO (`scripts/nwp_evolucion.py`): baja los pares tar + manifiesto,
verifica cada SHA-256 **antes** de escribir y funde las capturas, en orden cronológico, en un solo árbol. Solo extrae
ficheros regulares listados en el manifiesto, sin rutas absolutas ni `..`. Nunca sobrescribe: si dos capturas traen
el mismo ciclo con bytes distintos, se queda la primera (la congelada antes) y el conflicto se declara.

Las capturas solo contienen respuestas públicas de Open-Meteo y derivados; ningún secreto. El token
(`GITHUB_TOKEN` del workflow) se lee del entorno y nunca se imprime.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath

API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"
TAG_RE = re.compile(r"^archivo-nwp-\d{4}-\d{2}$")
ASSET_RE = re.compile(r"^captura-(\d{8}T\d{6}Z)\.(tar\.gz|manifest\.json)$")
MAX_ASSET_BYTES = 512 * 1024 * 1024          # tope por asset descargado
MAX_DESCOMPRIMIDO = 2 * 1024 * 1024 * 1024   # tope de lo que un tar puede ocupar extraído
MAX_MIEMBROS = 200_000                       # tope de entradas por tar (una captura real tiene decenas)


class Conflict(RuntimeError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def captura_utc(root: Path) -> str:
    """Marca UTC de la captura, leída de su índice (debe haber exactamente uno)."""
    idx = sorted((Path(root) / "indice").glob("*.json"))
    if len(idx) != 1:
        raise SystemExit(f"se esperaba un índice en {root}/indice y hay {len(idx)}")
    return idx[0].stem


def empaquetar(root, out):
    """Tar.gz determinista + manifiesto. Devuelve (ruta_tar, ruta_manifiesto)."""
    root, out = Path(root), Path(out)
    marca = captura_utc(root)
    files = sorted(p for p in root.rglob("*") if p.is_file())
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for p in files:
            data = p.read_bytes()
            ti = tarfile.TarInfo(str(p.relative_to(root)))
            ti.size, ti.mtime, ti.uid, ti.gid, ti.mode = len(data), 0, 0, 0, 0o644
            ti.uname = ti.gname = ""
            tf.addfile(ti, io.BytesIO(data))
    gz = io.BytesIO()
    with gzip.GzipFile(fileobj=gz, mode="wb", mtime=0, filename="") as g:
        g.write(buf.getvalue())
    tar_bytes = gz.getvalue()
    indice = json.loads((root / "indice" / f"{marca}.json").read_text(encoding="utf-8"))
    manifiesto = {"captura_utc": indice.get("captura_utc"), "marca": marca, "tar": f"captura-{marca}.tar.gz",
                  "tar_sha256": sha256(tar_bytes), "tar_bytes": len(tar_bytes),
                  "ficheros": {str(p.relative_to(root)): sha256(p.read_bytes()) for p in files},
                  "clase": "pronostico_congelado (prospectivo)", "fuente": "Open-Meteo vía scripts/nwp_capture.py"}
    out.mkdir(parents=True, exist_ok=True)
    t = out / manifiesto["tar"]
    m = out / f"captura-{marca}.manifest.json"
    t.write_bytes(tar_bytes)
    m.write_text(json.dumps(manifiesto, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    return t, m


def verificar(tar_path, manifiesto_path):
    """El tar coincide con su manifiesto y cada fichero con su SHA-256. Devuelve lista de errores."""
    man = json.loads(Path(manifiesto_path).read_text(encoding="utf-8"))
    return verificar_bytes(Path(tar_path).read_bytes(), man)


def verificar_bytes(tar_bytes, man):
    errores = []
    if sha256(tar_bytes) != man["tar_sha256"]:
        errores.append("SHA-256 del tar distinto del manifiesto")
    vistos = set()
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tf:
        miembros = []
        for ti in tf:                                   # contando: se para en el tope sin leer el resto
            miembros.append(ti)
            if len(miembros) > MAX_MIEMBROS:
                return errores + [f"más de {MAX_MIEMBROS} miembros"]
        if sum(ti.size for ti in miembros) > MAX_DESCOMPRIMIDO:   # antes de leer nada
            return errores + [f"el tar extraído superaría {MAX_DESCOMPRIMIDO} bytes"]
        for ti in miembros:
            if not ti.isfile():
                continue
            vistos.add(ti.name)
            if man["ficheros"].get(ti.name) != sha256(tf.extractfile(ti).read()):
                errores.append(f"{ti.name}: SHA-256 distinto")
    errores += [f"{f}: falta en el tar" for f in set(man["ficheros"]) - vistos]
    return errores


def tag_de(marca: str) -> str:
    return f"archivo-nwp-{marca[:4]}-{marca[4:6]}"


def _http(method, url, token, body=None, ctype="application/json"):
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "Content-Type": ctype,
         "User-Agent": "MeteoPortinatx-archivo"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            raw = r.read()
            return r.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"message": raw[:200].decode("utf-8", "replace")}


def asegurar_release(repo, tag, token, http=_http):
    st, rel = http("GET", f"{API}/repos/{repo}/releases/tags/{tag}", token)
    if st == 200:
        return rel
    if st != 404:
        raise RuntimeError(f"GET release {tag}: HTTP {st}")
    body = json.dumps({"tag_name": tag, "name": f"Archivo NWP {tag[-7:]}", "prerelease": True, "make_latest": "false",
                       "body": "Capturas prospectivas congeladas (NWP-05). Datos meteorológicos de Open-Meteo.com "
                               "(atribución requerida por su licencia) y derivados; "
                               "no es una previsión publicada ni un aviso. Assets inmutables: cada uno con su manifiesto "
                               "SHA-256. Verificar con scripts/nwp_archivo_release.py verificar."}).encode()
    st, rel = http("POST", f"{API}/repos/{repo}/releases", token, body)
    if st not in (200, 201):
        raise RuntimeError(f"crear release {tag}: HTTP {st} {rel.get('message', '') if rel else ''}")
    return rel


def publicar(dir_, repo, token, http=_http):
    """Sube el tar y el manifiesto a la release del mes. Nunca reemplaza. Devuelve {asset: estado}."""
    d = Path(dir_)
    mans = sorted(d.glob("captura-*.manifest.json"))
    if len(mans) != 1:
        raise SystemExit(f"se esperaba un manifiesto en {d} y hay {len(mans)}")
    man = json.loads(mans[0].read_text(encoding="utf-8"))
    rel = asegurar_release(repo, tag_de(man["marca"]), token, http)
    existentes = {a["name"]: a for a in rel.get("assets", [])}
    out = {}
    for f in (d / man["tar"], mans[0]):  # el manifiesto al final: si está, el tar ya subió
        data = f.read_bytes()
        a = existentes.get(f.name)
        if a:
            dig = (a.get("digest") or "").removeprefix("sha256:")
            if dig and dig != sha256(data):
                raise Conflict(f"{f.name}: ya existe en {rel['tag_name']} con otro contenido")
            out[f.name] = "omitido" if dig else "omitido_sin_digest"
            continue
        url = f"{UPLOADS}/repos/{repo}/releases/{rel['id']}/assets?" + urllib.parse.urlencode({"name": f.name})
        ctype = "application/gzip" if f.suffix == ".gz" else "application/json"
        st, resp = http("POST", url, token, data, ctype)
        if st not in (200, 201):
            raise RuntimeError(f"subir {f.name}: HTTP {st} {resp.get('message', '') if resp else ''}")
        dig = (resp.get("digest") or "").removeprefix("sha256:")
        if dig and dig != sha256(data):
            raise RuntimeError(f"{f.name}: GitHub devolvió un SHA-256 distinto del local")
        out[f.name] = "subido"
    return {"release": rel["tag_name"], "assets": out}


def _origen(url):
    u = urllib.parse.urlsplit(url)
    return u.scheme, u.hostname, u.port


class _SinTokenFuera(urllib.request.HTTPRedirectHandler):
    """La descarga de un asset redirige a la CDN de GitHub: el token no viaja a otro origen (esquema, host, puerto)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        nuevo = super().redirect_request(req, fp, code, msg, headers, newurl)
        if nuevo is not None and _origen(newurl) != _origen(req.full_url):
            nuevo.remove_header("Authorization")
        return nuevo


_ABRIR = urllib.request.build_opener(_SinTokenFuera).open


def _bajar(asset, token, abrir=None):
    """Bytes de un asset (por la API, que redirige a la CDN). Con tope de tamaño."""
    if (asset.get("size") or 0) > MAX_ASSET_BYTES:
        raise ValueError(f"{asset['name']}: {asset['size']} bytes supera el tope")
    h = {"Accept": "application/octet-stream", "User-Agent": "MeteoPortinatx-archivo"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    with (abrir or _ABRIR)(urllib.request.Request(asset["url"], headers=h), timeout=300) as r:
        data = r.read(MAX_ASSET_BYTES + 1)
    if len(data) > MAX_ASSET_BYTES:
        raise ValueError(f"{asset['name']}: supera el tope de {MAX_ASSET_BYTES} bytes")
    return data


def _paginado(http, url, token, que):
    """Todas las páginas de un listado de la API (100 por página)."""
    out, pagina = [], 1
    while True:
        st, items = http("GET", f"{url}?per_page=100&page={pagina}", token)
        if st != 200:
            raise RuntimeError(f"{que}: HTTP {st}")
        out += items or []
        if len(items or []) < 100:
            return out
        pagina += 1


def listar(repo, token, http=_http):
    """Capturas archivadas: [{marca, tar, manifiesto}] en orden cronológico, y las incompletas (sin su par).

    Los assets se listan por release y paginados: el listado de releases no garantiza traerlos todos."""
    pares = {}
    for rel in _paginado(http, f"{API}/repos/{repo}/releases", token, "listar releases"):
        if not TAG_RE.match(rel.get("tag_name") or ""):
            continue
        for a in _paginado(http, f"{API}/repos/{repo}/releases/{rel['id']}/assets", token, "listar assets"):
            m = ASSET_RE.match(a.get("name") or "")
            if m:
                pares.setdefault(m.group(1), {})["tar" if m.group(2) == "tar.gz" else "manifiesto"] = a
    completas = [{"marca": k, **v} for k, v in sorted(pares.items()) if len(v) == 2]
    incompletas = [{"marca": k, "falta": "manifiesto" if "tar" in v else "tar"}
                   for k, v in sorted(pares.items()) if len(v) != 2]
    return completas, incompletas


def _miembros_seguros(tf, man):
    """Valida el tar entero antes de escribir: solo ficheros regulares del manifiesto, con rutas relativas limpias."""
    errores, total, ok, vistos = [], 0, [], set()
    miembros = tf.getmembers()
    if len(miembros) > MAX_MIEMBROS:
        return [], [f"{len(miembros)} miembros (tope {MAX_MIEMBROS})"]
    for ti in miembros:
        pp = PurePosixPath(ti.name)
        if not ti.isfile():
            errores.append(f"{ti.name}: no es un fichero regular")
        elif pp.is_absolute() or ".." in pp.parts or "\\" in ti.name or not pp.parts:
            errores.append(f"{ti.name}: ruta no permitida")
        elif ti.name not in man["ficheros"]:
            errores.append(f"{ti.name}: no figura en el manifiesto")
        elif ti.name in vistos:
            errores.append(f"{ti.name}: repetido en el tar")
        else:
            vistos.add(ti.name)
            total += ti.size
            ok.append(ti)
    if total > MAX_DESCOMPRIMIDO:
        errores.append(f"extraído ocuparía {total} bytes (tope {MAX_DESCOMPRIMIDO})")
    return ok, errores


def _destino_seguro(dest, nombre):
    """Ruta final dentro de dest sin seguir enlaces: ningún componente existente puede ser un symlink ni un fichero
    donde se necesita un directorio. Devuelve (ruta, error)."""
    actual = dest
    partes = PurePosixPath(nombre).parts
    for i, parte in enumerate(partes):
        actual = actual / parte
        if actual.is_symlink():
            return None, f"{nombre}: {'/'.join(partes[:i + 1])} es un enlace simbólico"
        if i < len(partes) - 1 and actual.exists() and not actual.is_dir():
            return None, f"{nombre}: {'/'.join(partes[:i + 1])} existe y no es un directorio"
    if actual.exists() and not actual.is_file():
        return None, f"{nombre}: existe y no es un fichero"
    return actual, None


def extraer(tar_bytes, man, dest):
    """Escribe en dest los ficheros de un tar ya verificado. Nunca sobrescribe. Devuelve el balance.

    Todo se valida antes de la primera escritura (rutas, enlaces, SHA-256): una captura se escribe entera o nada,
    salvo un fallo de E/S a mitad, que se declara en `errores` con lo ya escrito en `nuevos`."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink():
        return {"nuevos": 0, "iguales": 0, "conflictos": [], "errores": ["el destino es un enlace simbólico"]}
    out = {"nuevos": 0, "iguales": 0, "conflictos": [], "errores": []}
    plan = []
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tf:
        miembros, out["errores"] = _miembros_seguros(tf, man)
        if out["errores"]:
            return out
        for ti in miembros:
            destino, err = _destino_seguro(dest, ti.name)
            data = tf.extractfile(ti).read() if not err else b""
            if not err and sha256(data) != man["ficheros"][ti.name]:
                err = f"{ti.name}: SHA-256 distinto"
            if err:
                out["errores"].append(err)
                return out
            plan.append((ti.name, destino, data))
    for nombre, destino, data in plan:
        if destino.exists():
            if sha256(destino.read_bytes()) == man["ficheros"][nombre]:
                out["iguales"] += 1
            else:
                out["conflictos"].append(nombre)       # se queda la captura anterior
            continue
        destino.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=destino.parent, prefix=".parcial-")   # nombre nuevo: no sigue enlaces
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp, destino)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        out["nuevos"] += 1
    return out


def recuperar(repo, dest, token=None, desde=None, hasta=None, ultimas=None, http=_http, bajar=_bajar, marca=None):
    """Baja, verifica y funde capturas en dest para NWP-EVO. desde/hasta: AAAAMMDD (UTC de la captura).

    Los SHA-256 (manifiesto y `digest` de GitHub) vienen de la misma release: detectan corrupción y subidas
    incompletas, no una manipulación por quien pueda escribir en las releases del repositorio."""
    if marca is not None and not re.fullmatch(r"\d{8}T\d{6}Z", marca):
        raise ValueError("invalid exact capture mark")
    completas, incompletas = listar(repo, token, http)
    sel = [c for c in completas if (not desde or c["marca"][:8] >= desde) and (not hasta or c["marca"][:8] <= hasta)]
    # Opt-in exact selection; never mix indexed profiles from different captures.
    if marca is not None:
        sel = [c for c in sel if c["marca"] == marca]
    if ultimas:
        sel = sel[-ultimas:]
    inf = {"repo": repo, "disponibles": len(completas), "seleccionadas": len(sel), "incompletas": incompletas,
           "recuperadas": [], "rechazadas": [], "conflictos": [], "ficheros_nuevos": 0}
    for c in sel:                                          # orden cronológico: la primera captura de un ciclo manda
        r = None
        try:
            man = json.loads(bajar(c["manifiesto"], token))
            if man.get("marca") != c["marca"] or man.get("tar") != c["tar"]["name"]:
                raise ValueError("el manifiesto no corresponde a su tar")
            tar_bytes = bajar(c["tar"], token)
            dig = (c["tar"].get("digest") or "").removeprefix("sha256:")
            errores = ["SHA-256 distinto del que declara GitHub"] if dig and dig != sha256(tar_bytes) else []
            errores = errores or verificar_bytes(tar_bytes, man)
            if not errores:
                r = extraer(tar_bytes, man, dest)
                errores = r["errores"]
        except (OSError, ValueError, KeyError, tarfile.TarError) as e:   # URLError es OSError
            errores = [f"{type(e).__name__}: {e}"]
        if r:
            inf["ficheros_nuevos"] += r["nuevos"]
        if errores:
            inf["rechazadas"].append({"marca": c["marca"], "errores": errores[:5],
                                      **({"ficheros_escritos_antes_del_fallo": r["nuevos"]} if r and r["nuevos"] else {})})
            continue
        inf["recuperadas"].append(c["marca"])
        inf["conflictos"] += [{"marca": c["marca"], "ruta": x, "se_queda": "captura anterior"} for x in r["conflictos"]]
    return inf


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("empaquetar")
    e.add_argument("--root", required=True)
    e.add_argument("--out", required=True)
    p = sub.add_parser("publicar")
    p.add_argument("--dir", required=True)
    p.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    v = sub.add_parser("verificar")
    v.add_argument("--tar", required=True)
    v.add_argument("--manifiesto", required=True)
    r = sub.add_parser("recuperar")
    r.add_argument("--dest", required=True)
    r.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    r.add_argument("--desde", help="AAAAMMDD (UTC de la captura)")
    r.add_argument("--hasta", help="AAAAMMDD")
    r.add_argument("--ultimas", type=int, help="solo las N capturas más recientes de la selección")
    r.add_argument("--marca", help="captura UTC exacta AAAAMMDDTHHMMSSZ; no mezclar índices")
    r.add_argument("--informe", help="JSON con el balance de la recuperación")
    a = ap.parse_args(argv)
    if a.cmd == "empaquetar":
        t, m = empaquetar(a.root, a.out)
        errores = verificar(t, m)
        print(json.dumps({"tar": t.name, "bytes": t.stat().st_size, "errores": errores}, ensure_ascii=False))
        return 1 if errores else 0
    if a.cmd == "verificar":
        errores = verificar(a.tar, a.manifiesto)
        print(json.dumps({"integro": not errores, "errores": errores}, ensure_ascii=False))
        return 1 if errores else 0
    token = os.environ.get("GITHUB_TOKEN")
    if a.cmd == "recuperar":
        if not a.repo:
            raise SystemExit("falta --repo")
        inf = recuperar(a.repo, a.dest, token, a.desde, a.hasta, a.ultimas, marca=a.marca)
        txt = json.dumps(inf, ensure_ascii=False, indent=1)
        if a.informe:
            Path(a.informe).write_text(txt, encoding="utf-8")
        print(txt)
        return 1 if inf["rechazadas"] else 0
    if not token or not a.repo:
        raise SystemExit("faltan GITHUB_TOKEN o --repo")
    print(json.dumps(publicar(a.dir, a.repo, token), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
