#!/usr/bin/env python3
"""Fase 0: archivo de capturas NWP-05 en Releases de GitHub, sin credenciales propias (token de Actions).

    python scripts/nwp_archivo_release.py empaquetar --root work/capturas --out work/paquete
    python scripts/nwp_archivo_release.py publicar   --dir work/paquete [--repo owner/name]
    python scripts/nwp_archivo_release.py verificar  --tar X.tar.gz --manifiesto X.manifest.json

Por cada ejecución de captura:
- `captura-<UTC>.tar.gz`: el árbol de `work/capturas` (pistas, modelos e índice) en un tar **determinista**
  (orden fijo, mtime/uid/gid a 0), de modo que la misma captura produce siempre los mismos bytes;
- `captura-<UTC>.manifest.json`: SHA-256 del tar y de cada fichero, copiado del índice de la captura.

Ambos se publican como *assets* de la release mensual `archivo-nwp-AAAA-MM` (prerelease, nunca «latest»).
**Nunca se reemplaza un asset:** si ya existe con el mismo SHA-256 (campo `digest` de GitHub) se omite; con otro
contenido es un conflicto y el proceso termina con error. No entra en el historial git ni en los clones.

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
import sys
import tarfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"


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
    tar_bytes = Path(tar_path).read_bytes()
    man = json.loads(Path(manifiesto_path).read_text(encoding="utf-8"))
    errores = []
    if sha256(tar_bytes) != man["tar_sha256"]:
        errores.append("SHA-256 del tar distinto del manifiesto")
    vistos = set()
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tf:
        for ti in tf.getmembers():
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
    req = urllib.request.Request(url, data=body, method=method, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "Content-Type": ctype, "User-Agent": "MeteoPortinatx-archivo"})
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
    if not token or not a.repo:
        raise SystemExit("faltan GITHUB_TOKEN o --repo")
    print(json.dumps(publicar(a.dir, a.repo, token), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
