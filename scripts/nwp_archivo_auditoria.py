#!/usr/bin/env python3
"""F0: auditoría periódica del archivo de capturas en Releases (integridad, huecos, restauración, volumen).

    python scripts/nwp_archivo_auditoria.py auditar [--repo o/r] [--desde 2026-12-01T22:00] [--descargar N]
        [--out informe.json]
    python scripts/nwp_archivo_auditoria.py restaurar --dir PAQUETE   # republica un paquete guardado como artefacto

Qué comprueba (sin escribir nada en GitHub):
1. **Pares completos:** cada `captura-<UTC>.tar.gz` tiene su `.manifest.json` y viceversa. Un tar sin manifiesto
   es una subida interrumpida: se marca `incompleta` y se puede restaurar desde el artefacto del run.
2. **Huella:** el `digest` SHA-256 que calcula GitHub para cada tar coincide con `tar_sha256` del manifiesto
   (se descargan solo los manifiestos, que pesan ~2 kB). Las N capturas más recientes se descargan enteras y se
   verifican fichero a fichero (`nwp_archivo_release.verificar`).
3. **Huecos:** la captura programada corre cada 2 h (a los :41 de las horas pares, UTC), pero GitHub descarta
   o retrasa muchas ejecuciones. Entre dos capturas consecutivas no deben pasar más de 9 h. Cada intervalo
   mayor es un hueco: **no se puede rellenar**, porque la captura es prospectiva y un pronóstico pasado no se
   reconstruye. Se registra para que la evaluación lo trate como UNKNOWN, no como dato.
4. **Volumen:** bytes por release y proyección mensual. Límites de GitHub: < 2 GiB por fichero y 1000 assets por
   release; sin límite al total de la release.

Restauración: el workflow de captura guarda el paquete también como artefacto de Actions (7 días). Si la subida a
la release falló, `restaurar` lo republica con las mismas reglas (nunca reemplaza un asset distinto).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nwp_archivo_release as ar  # noqa: E402

PATRON = re.compile(r"^captura-(\d{8}T\d{6}Z)\.(tar\.gz|manifest\.json)$")
HUECO_H = 9.0
LIMITE_ASSETS = 1000
LIMITE_FICHERO = 2 * 1024 ** 3


def marca_dt(marca: str) -> datetime:
    return datetime.strptime(marca, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)


def pares(assets):
    """{marca: {'tar': asset|None, 'manifiesto': asset|None}} y lista de assets ajenos al patrón."""
    out, ajenos = {}, []
    for a in assets:
        m = PATRON.match(a["name"])
        if not m:
            ajenos.append(a["name"])
            continue
        out.setdefault(m.group(1), {"tar": None, "manifiesto": None})["tar" if m.group(2) == "tar.gz" else "manifiesto"] = a
    return out, ajenos


def huecos(marcas, desde=None, ahora=None, max_h=HUECO_H):
    """Intervalos sin captura mayores que max_h, incluido el tramo final hasta `ahora`."""
    ts = sorted(marca_dt(m) for m in marcas)
    if desde is not None:
        ts = [t for t in ts if t >= desde]
        puntos = [desde] + ts
    else:
        puntos = ts
    if ahora is not None:
        puntos = puntos + [ahora]
    out = []
    for a, b in zip(puntos, puntos[1:]):
        h = (b - a).total_seconds() / 3600
        if h > max_h:
            out.append({"desde": a.isoformat(timespec="minutes"), "hasta": b.isoformat(timespec="minutes"),
                        "horas": round(h, 1), "capturas_perdidas_aprox": int(h // 6)})
    return out


def auditar_release(rel, leer_manifiesto, verificar_completo=None):
    """Auditoría de una release. leer_manifiesto(asset)->dict; verificar_completo(tar_asset, man_asset)->errores."""
    p, ajenos = pares(rel.get("assets", []))
    errores, incompletas, ok = [], [], []
    for marca, par in sorted(p.items()):
        if not par["tar"] or not par["manifiesto"]:
            incompletas.append({"marca": marca, "falta": "manifiesto" if par["tar"] else "tar"})
            continue
        man = leer_manifiesto(par["manifiesto"])
        dig = (par["tar"].get("digest") or "").removeprefix("sha256:")
        if not dig:
            errores.append(f"{marca}: GitHub no da digest del tar (no verificable sin descarga)")
        elif dig != man.get("tar_sha256"):
            errores.append(f"{marca}: digest del tar distinto del manifiesto")
        elif par["tar"]["size"] != man.get("tar_bytes"):
            errores.append(f"{marca}: tamaño del tar distinto del manifiesto")
        else:
            ok.append(marca)
    completas = []
    if verificar_completo:
        for marca in ok[-verificar_completo[0]:] if verificar_completo[0] else []:
            e = verificar_completo[1](p[marca]["tar"], p[marca]["manifiesto"])
            completas.append({"marca": marca, "errores": e})
            errores += [f"{marca}: {x}" for x in e]
    total = sum(a["size"] for a in rel.get("assets", []))
    return {"release": rel["tag_name"], "publica": not rel.get("draft", False), "prerelease": rel.get("prerelease"),
            "assets": len(rel.get("assets", [])), "bytes": total, "capturas_ok": ok, "incompletas": incompletas,
            "ajenos": ajenos, "errores": errores, "verificacion_completa": completas,
            "max_fichero_bytes": max((a["size"] for a in rel.get("assets", [])), default=0)}


def _api(path, token):
    req = urllib.request.Request(f"{ar.API}{path}", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "MeteoPortinatx-auditoria"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def _descargar(asset, token) -> bytes:
    req = urllib.request.Request(asset["url"], headers={
        "Authorization": f"Bearer {token}", "Accept": "application/octet-stream", "User-Agent": "MeteoPortinatx-auditoria"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def auditar(repo, token, desde=None, descargar=1, ahora=None):
    rels = [r for page in range(1, 6) for r in _api(f"/repos/{repo}/releases?per_page=100&page={page}", token)]
    rels = [r for r in rels if r["tag_name"].startswith("archivo-nwp-")]
    tmp = Path(tempfile.mkdtemp(prefix="auditoria-"))

    def leer(a):
        return json.loads(_descargar(a, token))

    def completo(tar_a, man_a):
        t, m = tmp / tar_a["name"], tmp / man_a["name"]
        t.write_bytes(_descargar(tar_a, token))
        m.write_bytes(_descargar(man_a, token))
        return ar.verificar(t, m)

    informes = [auditar_release(r, leer, (descargar, completo)) for r in sorted(rels, key=lambda r: r["tag_name"])]
    marcas = [m for i in informes for m in i["capturas_ok"]]
    ahora = ahora or datetime.now(timezone.utc)
    hs = huecos(marcas, desde, ahora)
    bytes_tot = sum(i["bytes"] for i in informes)
    dias = max(1e-9, ((ahora - marca_dt(min(marcas))).total_seconds() / 86400)) if marcas else None
    return {
        "auditado_utc": ahora.isoformat(timespec="seconds"), "repo": repo, "releases": informes,
        "capturas_validas": len(marcas), "huecos": hs, "bytes_total": bytes_tot,
        "proyeccion_mb_mes": round(bytes_tot / dias * 30 / 1e6, 1) if dias and len(marcas) > 1 else None,
        "limites": {"assets_por_release": LIMITE_ASSETS, "bytes_por_fichero": LIMITE_FICHERO},
        "alertas": [f"{i['release']}: {i['assets']} assets (>80 % del límite)" for i in informes if i["assets"] > 0.8 * LIMITE_ASSETS]
                   + [f"{i['release']}: fichero de {i['max_fichero_bytes']} bytes (>50 % del límite)"
                      for i in informes if i["max_fichero_bytes"] > LIMITE_FICHERO / 2],
        "integro": not any(i["errores"] or i["incompletas"] for i in informes),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("auditar")
    a1.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    a1.add_argument("--desde", help="inicio esperado de la captura programada (UTC ISO); antes no se cuentan huecos")
    a1.add_argument("--descargar", type=int, default=1, help="capturas recientes a verificar fichero a fichero")
    a1.add_argument("--out")
    a2 = sub.add_parser("restaurar")
    a2.add_argument("--dir", required=True)
    a2.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    a = ap.parse_args(argv)
    token = os.environ.get("GITHUB_TOKEN")
    if not token or not a.repo:
        raise SystemExit("faltan GITHUB_TOKEN o --repo")
    if a.cmd == "restaurar":
        print(json.dumps(ar.publicar(a.dir, a.repo, token), ensure_ascii=False))
        return 0
    desde = datetime.fromisoformat(a.desde).replace(tzinfo=timezone.utc) if a.desde else None
    inf = auditar(a.repo, token, desde, a.descargar)
    txt = json.dumps(inf, ensure_ascii=False, indent=1)
    if a.out:
        Path(a.out).write_text(txt, encoding="utf-8")
    print(json.dumps({k: inf[k] for k in ("capturas_validas", "huecos", "bytes_total", "proyeccion_mb_mes",
                                          "alertas", "integro")}, ensure_ascii=False))
    return 0 if inf["integro"] else 1


if __name__ == "__main__":
    sys.exit(main())


