#!/usr/bin/env python3
"""GEO-06b: construye una vista previa AISLADA del explorador de relieve (lab/terrain) en una carpeta.

No publica ni despliega nada: produce una carpeta autocontenida y verificada que el titular puede revisar o
alojar donde decida (docs/SEPI-GEO-06b.md). Añade una franja de «vista previa de laboratorio», `noindex`, un
manifiesto con SHA-256 y, con --css-local, la hoja de estilos de MapLibre como fichero propio **verificada
contra la integridad SRI ya fijada en index.html** (para alojamientos cuya CSP no admite hojas externas), junto
con su licencia BSD-3. Nada de terceros se copia al repositorio: solo a la carpeta de salida.

    python scripts/build_terrain_preview.py --out dist/terrain-preview [--css-local]
"""
import argparse
import base64
import hashlib
import json
import re
import shutil
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "lab" / "terrain"
ALLOWED_HOSTS = {"cdn.jsdelivr.net"}
FORBIDDEN = re.compile(r"(\.env$|\.key$|state\.json$|config\.env$|\.pem$)")
TAG = re.compile(r"<(script|link)\b[^>]*>", re.I | re.S)
ATTR = re.compile(r'([a-zA-Z-]+)\s*=\s*"([^"]*)"')
BANNER = ('<div id="preview-banner" role="note" style="background:#8a4b00;color:#fff;padding:.35rem 1rem;'
          'font:13px/1.4 system-ui,sans-serif">Vista previa de laboratorio (GEO-06): relieve real Copernicus GLO-30, '
          '<strong>sin datos meteorológicos</strong>. No es un producto, una previsión ni un aviso.</div>')
ROBOTS = '<meta name="robots" content="noindex,nofollow">'


def external_refs(html):
    """[(etiqueta, url, atributos)] de <script src> y <link href> absolutos."""
    out = []
    for m in TAG.finditer(html):
        attrs = dict(ATTR.findall(m.group(0)))
        url = attrs.get("src") or attrs.get("href") or ""
        if url.startswith(("http://", "https://", "//")):
            out.append((m.group(1).lower(), url, attrs))
    return out


def check_html(html):
    """Errores de seguridad de la página: hosts no permitidos, recursos sin SRI o sin crossorigin."""
    errs = []
    for tag, url, attrs in external_refs(html):
        host = re.sub(r"^(https?:)?//", "", url).split("/")[0]
        if host not in ALLOWED_HOSTS:
            errs.append(f"{tag} {url}: host no permitido")
        if not attrs.get("integrity", "").startswith("sha384-"):
            errs.append(f"{tag} {url}: sin integridad SRI sha384")
        if attrs.get("crossorigin") != "anonymous":
            errs.append(f"{tag} {url}: sin crossorigin=anonymous")
    return errs


def sri_sha384(data):
    return "sha384-" + base64.b64encode(hashlib.sha384(data).digest()).decode()


def inject(html):
    """Añade noindex tras el viewport y la franja de laboratorio tras <body>. Idempotente."""
    if ROBOTS not in html:
        html = re.sub(r'(<meta name="viewport"[^>]*>)', r"\1\n" + ROBOTS, html, count=1)
    if 'id="preview-banner"' not in html:
        html = re.sub(r"(<body[^>]*>)", r"\1\n" + BANNER, html, count=1)
    return html


def localize_css(html, fetch):
    """Sustituye cada hoja de estilos externa por un fichero propio tras verificar su SRI. Devuelve (html, {nombre: bytes})."""
    files = {}
    for tag, url, attrs in external_refs(html):
        if tag != "link" or attrs.get("rel") != "stylesheet":
            continue
        data = fetch(url)
        if sri_sha384(data) != attrs.get("integrity"):
            raise ValueError(f"la hoja {url} no coincide con su integridad SRI: no se usa")
        name = url.rstrip("/").split("/")[-1]
        files[name] = data
        html = html.replace(f'href="{url}"', f'href="{name}"', 1)
    return html, files


PERF_JS = Path(__file__).resolve().parent / "geo06b_perf.js"


def inject_perf(html):
    """Inserta perf.js justo después de la etiqueta de MapLibre (antes del código de la aplicación)."""
    m = re.search(r'<script src="https://cdn\.jsdelivr\.net/npm/maplibre-gl@[^"]+/dist/maplibre-gl\.js"[^>]*></script>', html)
    if not m:
        raise ValueError("no se encuentra la etiqueta de MapLibre: no se puede instrumentar")
    if 'src="perf.js"' in html:
        return html
    return html[:m.end()] + '\n<script src="perf.js"></script>' + html[m.end():]


def _fetch(url):
    with urllib.request.urlopen(url, timeout=60) as resp:
        return resp.read()


def build(out, css_local=False, fetch=_fetch, src=SRC, perf=False):
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(src, out, ignore=shutil.ignore_patterns("README.md", "data-full"))
    bad = [p for p in out.rglob("*") if FORBIDDEN.search(p.name)]
    if bad:
        raise ValueError(f"ficheros prohibidos en la vista previa: {bad}")
    html = (out / "index.html").read_text(encoding="utf-8")
    errs = check_html(html)
    if errs:
        raise ValueError("; ".join(errs))
    html = inject(html)
    if css_local:
        html, files = localize_css(html, fetch)
        for name, data in files.items():
            (out / name).write_bytes(data)
        (out / "THIRD_PARTY").mkdir(exist_ok=True)
        (out / "THIRD_PARTY" / "maplibre-gl-LICENSE.txt").write_bytes(
            fetch("https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.1/LICENSE.txt"))
    if perf:
        html = inject_perf(html)
        shutil.copyfile(PERF_JS, out / "perf.js")
    (out / "index.html").write_text(html, encoding="utf-8")
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                                check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    manifest = {"generado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "commit": commit,
                "css_local": css_local, "medida_rendimiento": perf,
                "ficheros": {p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                             for p in sorted(out.rglob("*")) if p.is_file()}}
    (out / "PREVIEW.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=Path("dist/terrain-preview"))
    ap.add_argument("--css-local", action="store_true")
    ap.add_argument("--perf", action="store_true", help="instrumentar con perf.js (panel de medida en el dispositivo)")
    a = ap.parse_args(argv)
    m = build(a.out, a.css_local, perf=a.perf)
    total = sum((a.out / k).stat().st_size for k in m["ficheros"])
    print(f"{a.out}: {len(m['ficheros']) + 1} ficheros, {total / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
