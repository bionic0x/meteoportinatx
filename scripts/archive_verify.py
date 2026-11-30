#!/usr/bin/env python3
"""DATA-PERSIST: verifica la integridad del archivo de instantáneas y restaura una instantánea.

    python scripts/archive_verify.py verify  --root ARCHIVO/snapshots [--ultimas N] [--json]
    python scripts/archive_verify.py restore --root ARCHIVO/snapshots --snapshot AAAA/MM/DD/HHMMZ --dest DIR

`verify` comprueba, para cada manifiesto (en orden cronológico):
- que cada fichero declarado existe y su SHA-256 coincide;
- que un fichero marcado `AUSENTE` no aparece en disco, y que no hay ficheros sin declarar;
- que `manifiesto_anterior_sha256` coincide con el SHA-256 del manifiesto anterior (cadena);
- los huecos: separación entre capturas mayor que la cadencia declarada (6 h) más una tolerancia.

Un hueco o un fichero ausente **no es un error de integridad**: se informa por separado, porque la ausencia está
declarada y nunca se rellena. Un hash distinto, un fichero sin declarar o una cadena rota sí lo son.

`restore` verifica primero la instantánea y su enlace con la anterior; si algo no cuadra, no restaura nada.
Descomprime en DEST sin sobrescribir ficheros existentes y copia el manifiesto para poder volver a comprobarla.

La cadena detecta corrupción, pérdidas y huecos, **no manipulación**: quien controla el archivo puede recalcularla.
"""
import argparse
import gzip
import hashlib
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

MANIFEST = "manifest.json"
CADENCE = timedelta(hours=6)
TOLERANCE = timedelta(minutes=45)       # retrasos normales de cron de GitHub; propuesta, no calibrada


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def manifests(root):
    return sorted(Path(root).glob("*/*/*/*/" + MANIFEST))


def check_snapshot(mpath):
    """Errores de integridad de una instantánea (lista vacía = íntegra) y sus ficheros ausentes."""
    errors, absent = [], []
    d = mpath.parent
    try:
        m = json.loads(mpath.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{mpath}: manifiesto ilegible ({type(exc).__name__})"], absent, None
    declared = m.get("ficheros", {})
    for name, info in declared.items():
        f = d / name
        if info.get("estado") == "AUSENTE":
            absent.append(name)
            if f.exists():
                errors.append(f"{f}: declarado AUSENTE pero existe")
            continue
        if not f.is_file():
            errors.append(f"{f}: falta en disco")
            continue
        data = f.read_bytes()
        if sha256(data) != info.get("sha256") or len(data) != info.get("bytes"):
            errors.append(f"{f}: SHA-256 o tamaño distinto del manifiesto")
    on_disk = {str(p.relative_to(d)) for p in d.rglob("*") if p.is_file() and p.name != MANIFEST}
    for extra in sorted(on_disk - set(declared)):
        errors.append(f"{d / extra}: fichero no declarado en el manifiesto")
    return errors, absent, m


def _captured(m):
    try:
        return datetime.fromisoformat(m["capturado_utc"])
    except (KeyError, TypeError, ValueError):
        return None


def verify(root, last=None):
    paths = manifests(root)
    if last:
        # Para comprobar el enlace de la primera instantánea revisada se necesita la anterior.
        paths = paths[-(last + 1):]
    report = {"instantaneas": 0, "errores": [], "ausentes": {}, "huecos": [], "primera": None, "ultima": None}
    prev_path, prev_m = None, None
    for i, p in enumerate(paths):
        errors, absent, m = check_snapshot(p)
        skip_counting = last and i == 0 and len(paths) > last     # solo sirve de ancla de la cadena
        if not skip_counting:
            report["instantaneas"] += 1
            report["errores"] += errors
            if absent:
                report["ausentes"][str(p.parent.relative_to(root))] = absent
        if m is not None and not skip_counting:
            expected = sha256(prev_path.read_bytes()) if prev_path else None
            got = m.get("manifiesto_anterior_sha256")
            if prev_path is None and got is not None and not last:
                report["errores"].append(f"{p}: primera instantánea con enlace a un manifiesto que no existe")
            elif prev_path is not None and got != expected:
                report["errores"].append(f"{p}: cadena rota (no enlaza con {prev_path.parent.relative_to(root)})")
            t0, t1 = _captured(prev_m) if prev_m else None, _captured(m)
            if t1 is None:
                report["errores"].append(f"{p}: capturado_utc ilegible")
            elif t0 is not None and t1 - t0 > CADENCE + TOLERANCE:
                report["huecos"].append({"desde": t0.isoformat(), "hasta": t1.isoformat(),
                                         "horas": round((t1 - t0).total_seconds() / 3600, 1)})
            rel = str(p.parent.relative_to(root))
            report["primera"] = report["primera"] or rel
            report["ultima"] = rel
        prev_path, prev_m = p, m
    report["integro"] = not report["errores"]
    return report


def restore(root, snapshot, dest):
    root, dest = Path(root), Path(dest)
    mpath = root / snapshot / MANIFEST
    if not mpath.is_file():
        raise SystemExit(f"no existe {mpath}")
    errors, absent, m = check_snapshot(mpath)
    ordered = manifests(root)
    idx = ordered.index(mpath)
    if idx > 0 and m is not None and m.get("manifiesto_anterior_sha256") != sha256(ordered[idx - 1].read_bytes()):
        errors.append(f"{mpath}: cadena rota respecto a la instantánea anterior")
    if errors:
        raise SystemExit("no se restaura; integridad fallida:\n" + "\n".join(errors))
    written = []
    for name, info in m["ficheros"].items():
        if info.get("estado") == "AUSENTE":
            continue
        out = dest / (name[:-3] if name.endswith(".gz") else name)
        if out.exists():
            raise SystemExit(f"no se sobrescribe {out}")
        out.parent.mkdir(parents=True, exist_ok=True)
        data = (root / snapshot / name).read_bytes()
        out.write_bytes(gzip.decompress(data) if name.endswith(".gz") else data)
        written.append(str(out.relative_to(dest)))
    (dest / MANIFEST).write_bytes(mpath.read_bytes())
    return {"restaurados": written, "ausentes": absent, "manifiesto": str(dest / MANIFEST)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify")
    v.add_argument("--root", required=True, type=Path)
    v.add_argument("--ultimas", type=int, default=None, help="revisar solo las N últimas (más su ancla)")
    v.add_argument("--json", action="store_true")
    r = sub.add_parser("restore")
    r.add_argument("--root", required=True, type=Path)
    r.add_argument("--snapshot", required=True, help="AAAA/MM/DD/HHMMZ")
    r.add_argument("--dest", required=True, type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "verify":
        rep = verify(a.root, a.ultimas)
        if a.json:
            print(json.dumps(rep, ensure_ascii=False, indent=1))
        else:
            print(f"{rep['instantaneas']} instantáneas ({rep['primera']} → {rep['ultima']}); "
                  f"{len(rep['errores'])} errores; {len(rep['huecos'])} huecos; "
                  f"{sum(len(x) for x in rep['ausentes'].values())} ficheros ausentes declarados")
            for e in rep["errores"]:
                print("ERROR", e)
        return 0 if rep["integro"] else 1
    res = restore(a.root, a.snapshot, a.dest)
    print(f"{len(res['restaurados'])} ficheros restaurados en {a.dest}; ausentes: {res['ausentes'] or 'ninguno'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
