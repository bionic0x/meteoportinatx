#!/usr/bin/env python3
"""Ledger de incidencias oficiales de nieve y hielo en las vías, y contraste con F3-C (EXPERIMENTAL).

    python3 scripts/ledger_carreteras.py capturar LEDGER.jsonl
    python3 scripts/ledger_carreteras.py comparar LEDGER.jsonl docs/datos/previsiones/*/carreteras.json

`capturar` lee una vez el estado oficial (`pirineo_carreteras.estado_oficial`: SCT, Bison Futé, Mobilitat Andorra)
y añade una línea por fuente con su estado y sus incidencias meteorológicas. Una fuente caída se guarda como
UNKNOWN: ese día no cuenta ni como «sin incidencias» ni como acierto. Pensado para ejecutarse a diario (o varias
veces al día) desde un programador externo; el repositorio no lo programa.

`comparar` asigna cada incidencia a una vía de F3-C (por número de carretera o, si no lo trae, por cercanía de ≤ 2 km
a sus muestras) y, para cada vía y día con fuente leída, compara:
  evento observado = alguna incidencia meteorológica ese día en la vía;
  evento previsto  = en la emisión de F3-C más reciente ANTERIOR al día, P(nieve, ventisca o rehielo en algún
                     tramo) ≥ 0,5.
Devuelve la tabla de contingencia, POD (aciertos / observados), FAR (falsas alarmas / previstos) y CSI.
Las incidencias oficiales no son una observación meteorológica completa: una vía sin incidencia puede haber tenido
nieve sin afectar al tráfico. Por eso es un contraste, no una calibración.
"""
import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import pirineo_carreteras as pc  # noqa: E402
import pirineo_orografia as oro  # noqa: E402

UMBRAL_P = 0.5
# Vías que cubre cada fuente: un día sin la fuente de esa vía leída no cuenta (D618 y D118 no tienen fuente abierta)
COBERTURA = {"sct": ("n260_toses", "n260_seu", "c16", "n154", "acc_estaciones"),
             "bison_fute": ("rn20_ariege", "rn20_puymorens", "rn22", "rn116"), "mobilitat": ("cg2", "cg3")}
DIST_KM = 2.0
# Número de vía publicado → vías de F3-C (varias si la vía está partida en tramos)
VIA = {"N-260": ("n260_toses", "n260_seu"), "N260": ("n260_toses", "n260_seu"), "C-16": ("c16",), "N-154": ("n154",),
       "N20": ("rn20_ariege", "rn20_puymorens"), "RN20": ("rn20_ariege", "rn20_puymorens"), "N22": ("rn22",),
       "RN22": ("rn22",), "N116": ("rn116",), "RN116": ("rn116",), "CG-2": ("cg2",), "CG-3": ("cg3",)}


def capturar(ledger: Path, fetch) -> int:
    st = pc.estado_oficial(fetch)
    ahora = datetime.now(timezone.utc).isoformat(timespec="minutes")
    n = 0
    with ledger.open("a", encoding="utf-8") as fh:
        for clave, f in st["fuentes"].items():
            if f["estado"] == "SIN_FEED":
                continue
            inc = [i for i in (f.get("incidencias") or []) if i.get("meteo")] if f["estado"] == "OK" else None
            fh.write(json.dumps({"capturado_utc": ahora, "fuente": clave, "estado": f["estado"], "incidencias_meteo": inc},
                                ensure_ascii=False) + "\n")
            n += 1
    return n


def vias_de(inc: dict, roads: dict) -> set[str]:
    num = (inc.get("carretera") or "").upper().replace(" ", "")
    for k, v in VIA.items():
        if num == k.replace(" ", ""):
            return set(v)
    lat, lon = inc.get("lat"), inc.get("lon")
    if lat is None or lon is None:
        return set()
    return {rid for rid, r in roads.items()
            if any(math.hypot((m["lat"] - lat) * 111.3, (m["lon"] - lon) * 82.0) <= DIST_KM for m in r["muestras"])}


def previsto(emisiones: list[dict], rid: str, dia: str):
    prev = [e for e in emisiones if e.get("emitido_utc", "")[:10] < dia]
    if not prev:
        return None
    d = ((prev[-1].get("carreteras", {}).get(rid) or {}).get("diario") or {}).get(dia)
    if not d:
        return None
    ps = [d[k].get("p_algun_tramo") for k in ("nieve", "ventisca", "rehielo")]
    if any(not isinstance(p, (int, float)) for p in ps):
        return None
    return max(ps) >= UMBRAL_P


def comparar(lineas: list[dict], emisiones: list[dict], roads: dict) -> dict:
    leido: dict[str, set] = {}                       # día → vías cubiertas por alguna fuente OK ese día
    obs: dict[tuple, bool] = {}
    for ln in lineas:
        dia = ln["capturado_utc"][:10]
        if ln["estado"] != "OK":
            continue
        leido.setdefault(dia, set()).update(r for r in COBERTURA.get(ln["fuente"], ()) if r in roads)
        for inc in ln["incidencias_meteo"] or []:
            for rid in vias_de(inc, roads):
                obs[(rid, dia)] = True
    tabla = {"aciertos": 0, "fallos": 0, "falsas_alarmas": 0, "negativos_correctos": 0, "sin_prevision": 0}
    for dia, vias in sorted(leido.items()):
        for rid in sorted(vias):
            p = previsto(emisiones, rid, dia)
            o = obs.get((rid, dia), False)
            if p is None:
                tabla["sin_prevision"] += 1
            elif p and o:
                tabla["aciertos"] += 1
            elif o:
                tabla["fallos"] += 1
            elif p:
                tabla["falsas_alarmas"] += 1
            else:
                tabla["negativos_correctos"] += 1
    a, b, c = tabla["aciertos"], tabla["falsas_alarmas"], tabla["fallos"]
    return {"tabla": tabla,
            "pod": round(a / (a + c), 2) if a + c else "UNKNOWN",
            "far": round(b / (a + b), 2) if a + b else "UNKNOWN",
            "csi": round(a / (a + b + c), 2) if a + b + c else "UNKNOWN",
            "nota": "incidencias oficiales ≠ observación completa; contraste, no calibración"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("capturar")
    a1.add_argument("ledger", type=Path)
    a2 = sub.add_parser("comparar")
    a2.add_argument("ledger", type=Path)
    a2.add_argument("emisiones", type=Path, nargs="+")
    a = ap.parse_args(argv)
    if a.cmd == "capturar":
        import portinatx_degen as pd  # cliente HTTP del motor (agente de usuario propio y reintentos)
        print(f"{capturar(a.ledger, lambda u: pd.http_get(u, timeout=20, retries=1))} fuentes registradas en {a.ledger}")
        return 0
    lineas = [json.loads(x) for x in a.ledger.read_text(encoding="utf-8").splitlines() if x.strip()]
    emis = sorted((json.loads(p.read_text(encoding="utf-8")) for p in a.emisiones), key=lambda e: e.get("emitido_utc", ""))
    roads = (oro.load() or {}).get("carreteras", {})
    print(json.dumps(comparar(lineas, emis, roads), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
