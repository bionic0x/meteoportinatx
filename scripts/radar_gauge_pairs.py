#!/usr/bin/env python3
"""Archivo de pares radar–pluviómetro en el repositorio (#21).

Hasta ahora `bias_pairs` vivía solo en el estado local del motor, que Pages/CI no conserva (n=0 en cada ciclo). Este
script lee un `core.json` publicado y añade al archivo `archivo/radar-pluviometro/pares.jsonl` los pares
NUEVOS de ese ciclo (`governance.bias_radar_gauge.pares_nuevos`). Es idempotente: la clave (estación, lectura) nunca se
repite, y un ciclo sin pares no escribe nada (ausencia de pares = UNKNOWN, no 0). No toca avisos ni la relación Z–R.

Uso:  python scripts/radar_gauge_pairs.py core.json [--archivo RUTA] [--check]
Quien lo ejecute en CI y haga commit decide el titular (ver docs/RADAR-PLUVIOMETRO-PARES.md); aquí no se publica nada.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ARCHIVO = Path(__file__).resolve().parent.parent / "archivo/radar-pluviometro/pares.jsonl"
CAMPOS = ("t", "reading", "gauge", "station", "dist_km", "at")
MAX_PARES_CICLO = 500          # el core.json publicado es dato no confiable: topes contra una avería o un JSON hinchado
QPE_FIELDS = ("marshall_palmer", "tropical")
MAX_CADENA = 200
MAX_BYTES_ARCHIVO = 50 * 1024 * 1024


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) != float("inf")


def pares_del_ciclo(core: dict) -> list[dict]:
    """Pares válidos del ciclo; los malformados se descartan, nunca se completan con 0. Solo se copian claves conocidas."""
    if not isinstance(core, dict):
        return []
    governance = core.get("governance")
    b = governance.get("bias_radar_gauge") if isinstance(governance, dict) else None
    lista = b.get("pares_nuevos") if isinstance(b, dict) else None
    out = []
    for p in (lista if isinstance(lista, list) else [])[:MAX_PARES_CICLO]:
        if not isinstance(p, dict) or any(p.get(k) is None for k in CAMPOS):
            continue
        if not all(isinstance(p[k], str) and 0 < len(p[k].strip()) <= MAX_CADENA for k in ("t", "reading", "station", "at")):
            continue
        if not (_num(p["gauge"]) and _num(p["dist_km"])):
            continue
        if p["gauge"] < 0 or p["dist_km"] < 0 or p["at"] not in ("pluviometro", "punto"):
            continue
        try:
            stamp = datetime.fromisoformat(p["t"].replace("Z", "+00:00"))
            if stamp.utcoffset() is None:
                continue
        except ValueError:
            continue
        qpe = {k: p[k] for k in QPE_FIELDS if _num(p.get(k)) and p[k] >= 0}
        if not qpe or any(k in p and k not in qpe for k in QPE_FIELDS):
            continue
        par = {k: p[k] for k in CAMPOS}
        par.update(qpe)
        par["ciclo"] = str(core.get("cycle_id"))[:MAX_CADENA]
        par["motor"] = str(core.get("engine"))[:MAX_CADENA]
        out.append(par)
    return out


def claves(archivo: Path) -> set[tuple]:
    if not archivo.exists():
        return set()
    if archivo.stat().st_size > MAX_BYTES_ARCHIVO:
        raise SystemExit("el archivo supera el tope; revisar a mano antes de seguir")
    ks = set()
    for ln in archivo.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            ks.add((r.get("station"), r.get("reading")))
    return ks


def pares_nuevos(core: dict, archivo: Path) -> list[dict]:
    ya = claves(archivo)
    nuevos = []
    for p in pares_del_ciclo(core):
        k = (p["station"], p["reading"])
        if k not in ya:
            ya.add(k)
            nuevos.append(p)
    return nuevos


def anadir(core: dict, archivo: Path = ARCHIVO) -> int:
    nuevos = pares_nuevos(core, archivo)
    if nuevos:
        payload = "".join(json.dumps(p, ensure_ascii=False, sort_keys=True) + "\n" for p in nuevos)
        size = archivo.stat().st_size if archivo.exists() else 0
        if size + len(payload.encode("utf-8")) > MAX_BYTES_ARCHIVO:
            raise SystemExit("el archivo superaría el tope; revisar a mano antes de seguir")
        archivo.parent.mkdir(parents=True, exist_ok=True)
        with archivo.open("a", encoding="utf-8") as f:
            f.write(payload)
    return len(nuevos)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("core")
    ap.add_argument("--archivo", type=Path, default=ARCHIVO)
    ap.add_argument("--check", action="store_true", help="solo cuenta los pares nuevos, no escribe")
    a = ap.parse_args(argv)
    core = json.loads(Path(a.core).read_text(encoding="utf-8"))
    if a.check:
        print(len(pares_nuevos(core, a.archivo)))
        return 0
    print(anadir(core, a.archivo))
    return 0


if __name__ == "__main__":
    sys.exit(main())
