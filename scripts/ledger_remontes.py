#!/usr/bin/env python3
"""Ledger de cierres de remontes por viento y calibración del coeficiente de abrigo (EXPERIMENTAL).

    python3 scripts/ledger_remontes.py registrar LEDGER.jsonl observaciones.csv
    python3 scripts/ledger_remontes.py calibrar LEDGER.jsonl docs/datos/previsiones/*/prevision.json

`observaciones.csv`: `fecha,estacion,remonte,abierto,motivo,fuente`, una fila por remonte de cima y día, copiada
del parte oficial (Altiservice, lesangles.com, grandvalira.com, masella.com). `abierto` es si/no; `motivo` es el
que publica la estación (p. ej. «vent», «viento»). Solo se cuenta como cierre por viento si el parte lo dice: un
remonte cerrado sin motivo NO es un cierre por viento, y un día sin parte es UNKNOWN (no se registra).
Aún no hay lector automático de partes: sus formatos cambian y se registran a mano o con un lector aparte.

`calibrar` cruza cada registro con la previsión congelada más reciente emitida ANTES de ese día (sin mirar al
futuro): viento a 700 hPa (mediana del máximo diario) y clase de abrigo de la cima con el rumbo medio del día.
Llama a `relieve_prevision.calibrar_k_abrigo`; por debajo de 30 registros por clase el resultado es INSUFICIENTE.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import pirineo_orografia as oro  # noqa: E402
import relieve_prevision as rel  # noqa: E402

PALABRAS_VIENTO = ("vent", "viento", "wind", "vend")


def es_cierre_por_viento(abierto: str, motivo: str) -> bool | None:
    a = (abierto or "").strip().lower()
    if a in ("si", "sí", "oui", "yes", "1"):
        return False
    if a in ("no", "non", "0"):
        return any(p in (motivo or "").lower() for p in PALABRAS_VIENTO)
    return None                                     # estado desconocido: no se registra


def registrar(ledger: Path, csv_path: Path) -> int:
    n = 0
    with csv_path.open(encoding="utf-8", newline="") as fh, ledger.open("a", encoding="utf-8") as out:
        for r in csv.DictReader(fh):
            c = es_cierre_por_viento(r.get("abierto"), r.get("motivo"))
            if c is None or not r.get("fecha") or not r.get("estacion"):
                continue
            out.write(json.dumps({"fecha": r["fecha"], "estacion": r["estacion"], "remonte": r.get("remonte"),
                                  "cerrado_por_viento": c, "motivo": r.get("motivo"), "fuente": r.get("fuente")},
                                 ensure_ascii=False) + "\n")
            n += 1
    return n


def registros_para_calibrar(ledger_rows: list[dict], previsiones: list[dict], doc: dict) -> list[dict]:
    """Une cada cierre con la emisión anterior a su día; devuelve {abrigo_clase, v700_kmh, cerrado_por_viento}."""
    previsiones = sorted(previsiones, key=lambda p: p.get("emitido_utc", ""))
    out = []
    for r in ledger_rows:
        prev = [p for p in previsiones if p.get("emitido_utc", "")[:10] < r["fecha"]]
        if not prev:
            continue
        est = prev[-1].get("estaciones", {}).get(r["estacion"]) or {}
        v = (est.get("viento") or {}).get(r["fecha"]) or {}
        vmax, rumbo = (v.get("viento700_max_kmh_p50_p90") or [None])[0], v.get("direccion700_media")
        pid = est.get("punto_relieve")
        cid = doc.get("cima_de_estacion", {}).get(pid)
        cima = doc.get("cimas", {}).get(cid) or doc.get("puntos", {}).get(cid)
        ab = oro.abrigo_sector(cima, rumbo) if cima and rumbo is not None else {"estado": "UNKNOWN"}
        if vmax is None or ab.get("estado") != "OK":
            continue
        out.append({"abrigo_clase": ab["abrigo_clase"], "v700_kmh": vmax,
                    "cerrado_por_viento": r["cerrado_por_viento"], "fecha": r["fecha"], "estacion": r["estacion"]})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("registrar")
    a1.add_argument("ledger", type=Path)
    a1.add_argument("csv", type=Path)
    a2 = sub.add_parser("calibrar")
    a2.add_argument("ledger", type=Path)
    a2.add_argument("previsiones", type=Path, nargs="+")
    a = ap.parse_args(argv)
    if a.cmd == "registrar":
        print(f"{registrar(a.ledger, a.csv)} registros añadidos a {a.ledger}")
        return 0
    rows = [json.loads(x) for x in a.ledger.read_text(encoding="utf-8").splitlines() if x.strip()]
    prevs = [json.loads(p.read_text(encoding="utf-8")) for p in a.previsiones]
    regs = registros_para_calibrar(rows, prevs, oro.load() or {})
    print(json.dumps({"registros_utilizables": len(regs), "calibracion": rel.calibrar_k_abrigo(regs),
                      "nota": "k por defecto sin calibrar hasta tener ≥ 30 registros por clase"}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
