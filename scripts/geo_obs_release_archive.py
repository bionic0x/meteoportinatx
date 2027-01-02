"""Archivo permanente, en una Release pública, de los artefactos que lee la comprobación científica de release/0.8.0-dev.

GitHub borra los artefactos de Actions (estos, el 18 y 19-1-2027). `inspect` los descarga, comprueba su SHA-256 y busca datos
que no deban publicarse; `publish` crea la Release solo si la inspección está limpia, y nunca la sobrescribe; `restore` la
descarga en una carpeta limpia y vuelve a comprobarla. Los scripts la leen a través de scripts/archivo_gh/gh.
"""
import argparse
import importlib.machinery
import importlib.util
import io
import json
import re
import subprocess
import sys
import zipfile
import zlib
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from alp_seed_preserve import asset_name, download, gh, release_exists, verify_dir  # noqa: E402

MANIFEST = Path(__file__).resolve().parents[1]/"docs/datos/geo-obs/archivo-release-manifest.json"
PRIVATE = {
    "credencial": rb"gh[pousr]_[A-Za-z0-9]{20,}|ya29\.[\w-]{10,}|AKIA[0-9A-Z]{16}|eyJ[\w-]{20,}\.[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY",
    "clave": rb"(?i)[\"']?(?:password|passwd|refresh_token|access_token|client_secret|api_?key|authorization)[\"']?\s*[:=]\s*[\"'][^\"'\s]{6,}",
    "enlace firmado": rb"(?i)X-Amz-Signature=|[?&](?:sig|signature|access_token|token|api_?key)=[\w%.-]{8,}",
    "correo": rb"(?i)[\w.+-]{2,}@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,10}\b",
    "Drive": rb"(?i)drive\.google\.com|docs\.google\.com|[\"'](?:folder|file)_id[\"']\s*:",
    "ruta personal": rb"(?i)/home/(?!runner\b)[a-z][\w.-]+/|/Users/[a-z][\w.-]+/|[A-Z]:\\{1,2}(?:Users|Documents and Settings)\\",
    "nombre de persona": rb"(?is)<(?:\w+:)?(?:observer|contactPerson|operator|creator|lastModifiedBy)\b[^>]*>\s*(?:<[^>]*>\s*)*[^<>\s][^<>]{2,}"}
SOURCES = {
    "ECMWF": rb"(?i)ecmwf", "NOAA": rb"(?i)\bnoaa\b|nomads|\bgfs", "WSL/EnviDat": rb"(?i)envidat|weissfluhjoch|wsl institute",
    "Météo-France": rb"(?i)m[e\xc3\xa9]{1,2}t[e\xc3\xa9]{1,2}o-?france|meteo\.data\.gouv|arome", "Copernicus": rb"(?i)copernicus|sentinel",
    "SMN Andorra": rb"(?i)meteo\.ad\b|estatneu", "Meteocat": rb"(?i)meteocat|xema|transparenciacatalunya", "OpenStreetMap": rb"(?i)openstreetmap",
    "Open-Meteo": rb"(?i)open-meteo", "openEO": rb"(?i)openeo"}
UNCLEAR = ("SMN Andorra", "Meteocat")  # reutilización sin aclarar: se dice en qué archivos aparecen
BINARY = (".grib2", ".grib", ".nc", ".jp2", ".tif", ".tiff", ".png")
MAX_MEMBER = 400_000_000


def load(path=MANIFEST):
    doc = json.loads(path.read_text(encoding="utf-8"))
    rows = doc["artifacts"]
    if (doc["schema"] != "geo-obs-release-archive/1" or not re.fullmatch(r"archivo-geo-obs-[\w.-]{1,40}", doc["release_tag"])
            or not rows or len({r["artifact_id"] for r in rows}) != len(rows) or not doc["attribution"]
            or any(not re.fullmatch(r"[0-9a-f]{64}", r["sha256"]) or not re.fullmatch(r"[\w.-]{1,80}", r["name"]) for r in rows)):
        raise ValueError("invalid archive manifest")
    return doc


def readable(data):
    """El contenido y, además, sin los ceros de UTF-16 y con los flujos comprimidos de un PDF abiertos."""
    parts = [data]
    if b"\0" in data[:4000]:
        parts.append(data.replace(b"\0", b""))
    if data[:5] == b"%PDF-":
        for stream in re.findall(rb"stream\r?\n(.*?)endstream", data, re.S):
            try:
                parts.append(zlib.decompressobj().decompress(stream, 20_000_000))
            except zlib.error:
                continue
    return b"\n".join(parts)


def scan(raw, prefix=""):
    """(avisos, fuentes, miembros). Entra en los ZIP interiores. Un aviso da el tipo y el archivo, nunca el texto hallado."""
    alerts, sources, members = [], Counter(), 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if archive.testzip() is not None:
            raise ValueError("damaged ZIP")
        for info in archive.infolist():
            members += 1
            name = prefix+info.filename
            if info.file_size > MAX_MEMBER:
                raise ValueError("oversized member")
            data = archive.read(info)
            if zipfile.is_zipfile(io.BytesIO(data)):
                inner = scan(data, name+"!")
                alerts += inner[0]
                sources += inner[1]
                members += inner[2]
                continue
            for kind, pattern in SOURCES.items():
                hits = len(re.findall(pattern, data))
                sources[kind] += bool(hits)
                if hits and kind in UNCLEAR:
                    print("FUENTE", kind, name, f"{hits} menciones en {len(data)} bytes")
            if not name.lower().endswith(BINARY):
                text = readable(data)
                alerts += [(kind, name) for kind, pattern in PRIVATE.items() if re.search(pattern, text)]
            if info.filename.endswith("datacite.json"):
                print("CITA", name, citation(data))
            if info.filename.endswith("dataset.json"):
                print("LICENCIA", name, declared_licence(data))
    return alerts, +sources, members


def declared_licence(data):
    """Licencia y organismo de una ficha de data.gouv.fr."""
    try:
        d = json.loads(data)
        return [d.get("license"), (d.get("organization") or {}).get("name"), str(d.get("last_modified") or d.get("last_update"))[:10]]
    except (ValueError, AttributeError) as exc:
        return f"no legible: {type(exc).__name__}"


def citation(data):
    """Autores, año, DOI y licencia que declara DataCite, para la atribución."""
    try:
        a = json.loads(data)["data"]["attributes"]
        return [a["doi"], a["publicationYear"], "; ".join(c["name"] for c in a["creators"]), [x.get("rightsUri") or x.get("rights") for x in a["rightsList"]]]
    except (ValueError, KeyError, TypeError) as exc:
        return f"no legible: {type(exc).__name__}"


def masked(kind, data):
    """Descripción sin el valor: dominio de un correo, o servidor, parámetros y caducidad de un enlace firmado."""
    if kind == "correo":
        return sorted({m.split(b"@")[1].decode() for m in re.findall(PRIVATE[kind], data)})
    if kind != "enlace firmado":
        return []
    out = set()
    for url in re.findall(rb"https?://[^\s\"'<>\\]+", data):
        if re.search(PRIVATE[kind], url):
            parts = urlsplit(url.decode("ascii", "replace").replace("&amp;", "&"))
            query = parse_qs(parts.query)
            out.add((parts.hostname, tuple(sorted(query)), *(f"{k}={query[k][0]}" for k in ("X-Amz-Date", "X-Amz-Expires", "Expires", "se") if k in query)))
    return sorted(out)


def member(raw, name):
    outer, _, inner = name.partition("!")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        data = archive.read(outer)
    return member(data, inner) if inner else data


def inspect(doc, folder):
    problems, found = verify_dir(folder, doc), []
    if problems:
        raise SystemExit("descarga no verificada: "+"; ".join(problems))
    for row in doc["artifacts"]:
        raw = (folder/asset_name(row)).read_bytes()
        alerts, sources, members = scan(raw)
        found += [(row["artifact_id"], *a) for a in alerts]
        for kind, name in alerts:
            if kind != "nombre de persona":
                print("DETALLE", row["artifact_id"], kind, name, masked(kind, member(raw, name)))
        print(row["artifact_id"], row["name"], f"{row['bytes']} bytes, {members} miembros", dict(sources))
    groups = Counter((aid, kind, name.partition("!")[0]) for aid, kind, name in found)
    for (aid, kind, name), n in groups.items():
        print("AVISO", aid, kind, name, f"({n} archivos)")
    return found


def reviewed(doc, found):
    """Avisos sin revisar en el manifiesto. Revisar un ZIP interior cubre ese tipo de aviso en sus miembros."""
    return [a for a in found if not any(a[:2] == (r["artifact_id"], r["kind"]) and (a[2] == r["member"] or a[2].startswith(r["member"]+"!"))
                                        for r in doc.get("reviewed_alerts", []))]


def publish(doc, folder, repo, target, *, run=subprocess.run):
    tag = doc["release_tag"]
    if release_exists(tag, repo, run=run):
        return "exists"
    sums = folder/"SHA256SUMS.txt"
    sums.write_text("".join(f"{r['sha256']}  {asset_name(r)}\n" for r in doc["artifacts"]), encoding="utf-8")
    credit = folder/"ATRIBUCION.txt"
    credit.write_text("\n".join(doc["attribution"])+"\n", encoding="utf-8")
    notes = ("Copia permanente de los artefactos que lee la comprobación científica de release/0.8.0-dev. Cada archivo conserva el SHA-256 "
             "que GitHub declaró al subirlo. Datos experimentales de terceros y resultados derivados: no es una versión del producto ni un aviso. "
             "Cada fuente mantiene su licencia; ver ATRIBUCION.txt.\n\n"+"\n".join(f"- {line}" for line in doc["attribution"]))
    gh(["release", "create", tag, "--repo", repo, "--prerelease", "--target", target, "--title", "GEO-OBS · recibos y originales 2027-01 (archivo)",
        "--notes", notes, *[str(folder/asset_name(r)) for r in doc["artifacts"]], str(sums), str(credit)], run=run)
    return "created"


def public_reader():
    """El mismo lector que usarán los scripts: descarga sin credenciales, de la dirección pública."""
    path = Path(__file__).resolve().parent/"archivo_gh/gh"
    loader = importlib.machinery.SourceFileLoader("archivo_gh", str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("archivo_gh", loader))
    loader.exec_module(module)
    return module.fetch


def restore(doc, folder, fetch=None):
    folder.mkdir(parents=True)
    fetch = fetch or public_reader()
    for row in doc["artifacts"]:
        (folder/asset_name(row)).write_bytes(fetch(row, doc["release_tag"]))
    problems = verify_dir(folder, doc)
    if problems:
        raise SystemExit("restauración no verificada: "+"; ".join(problems))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("order", choices=("inspect", "publish", "restore"))
    p.add_argument("--dir", type=Path, required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--target")
    a = p.parse_args()
    doc = load()
    if a.order == "restore":
        restore(doc, a.dir)
        print("restaurados y verificados", len(doc["artifacts"]))
        return
    download(doc, a.dir, a.repo)
    pending = reviewed(doc, inspect(doc, a.dir))
    if pending:
        raise SystemExit(f"{len(pending)} avisos sin revisar: no se publica")
    print("inspección limpia:", len(doc["artifacts"]), "artefactos")
    if a.order == "publish":
        if not a.target:
            p.error("--target required")
        print("Release", publish(doc, a.dir, a.repo, a.target))


if __name__ == "__main__":
    main()
