"""Pirineo Nowcast · saber local de observadores y eficiencia nival medida por rumbo (EXPERIMENTAL).

Solo biblioteca estándar. Lee `pirineo_saber_local.json` y, para un punto del modelo de relieve y un rumbo a 700 hPa,
devuelve qué dicen los observadores de esa zona con ese régimen y, si la zona tiene estación nivológica de la XEMA,
la eficiencia medida y su contraste con el forzamiento orográfico del modelo.

Es una capa informativa al lado del relieve: no cambia `pirineo_orografia` (realce, cota ni cubeta) ni ningún peso
operacional. Sin testimonio = UNKNOWN (no significa que no nieve). No es un aviso oficial.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

VERSION = "0.1.0"
DATA = Path(__file__).resolve().with_name("pirineo_saber_local.json")
SECTORES = ("W", "WNW", "NW", "NNW", "N", "NE", "E", "SE", "S", "SW")
_N16 = ("N", "N", "NE", "NE", "E", "SE", "SE", "SE", "S", "SW", "SW", "SW", "W", "WNW", "NW", "NNW")
CLASES = ("muy_eficaz", "eficaz", "debil", "nulo", "foehn")


def load(path: Path | None = None) -> dict | None:
    """Tabla del saber local o None (UNKNOWN) si falta o no tiene el esquema esperado."""
    p = path or DATA
    try:
        try:
            raw = p.read_bytes()
        except OSError:
            loader = globals().get("__loader__")              # dentro del .pyz (zipimport)
            if path is not None or not hasattr(loader, "get_data"):
                raise
            # Keep the loader's archive path; resolving it can change /var to /private/var on macOS.
            raw = loader.get_data(str(Path(__file__).with_name(p.name)))
        doc = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        return None
    try:
        if doc.get("schema") != 1 or tuple(doc.get("sectores") or ()) != SECTORES or not isinstance(doc.get("zonas"), dict):
            return None
        fuentes = doc.get("fuentes") or {}
        if not isinstance(fuentes, dict):
            return None
        for z in doc["zonas"].values():
            if not isinstance(z.get("puntos"), list):
                return None
            for t in (z.get("testimonio") or {}).values():
                if t.get("clase") not in CLASES or not t.get("fuentes") or any(f not in fuentes for f in t["fuentes"]):
                    return None                # testimonio sin clase válida o sin fuente trazable: no se publica
        for r in doc.get("reglas") or []:
            if not isinstance(r.get("regimen"), list) or any(f not in fuentes for f in r.get("fuentes", [])):
                return None
    except (AttributeError, TypeError):        # JSON válido con forma inesperada: UNKNOWN, no excepción
        return None
    return doc


def sector(wdir: float | None) -> str | None:
    if wdir is None or not math.isfinite(wdir):
        return None
    return _N16[int(((wdir % 360.0) + 11.25) // 22.5) % 16]


def zona_de(doc: dict, punto: str) -> str | None:
    for zid, z in doc["zonas"].items():
        if punto in (z.get("puntos") or []):
            return zid
    return None


def lectura(doc: dict | None, punto: str, wdir: float | None) -> dict:
    """Qué dicen los observadores y la XEMA del punto con el rumbo dado. Nunca convierte la falta de dato en 'nulo'."""
    if doc is None:
        return {"estado": "UNKNOWN", "motivo": "falta src/pirineo_saber_local.json"}
    zid = zona_de(doc, punto)
    if zid is None:
        return {"estado": "UNKNOWN", "motivo": "punto sin zona de saber local"}
    s = sector(wdir)
    z = doc["zonas"][zid]
    out = {"estado": "UNKNOWN", "zona": zid, "zona_nombre": z.get("nombre"), "rumbo": s}
    if s is None:
        return {**out, "motivo": "sin rumbo a 700 hPa"}
    t = (z.get("testimonio") or {}).get(s)
    if t:
        out["testimonio"] = {"clase": t["clase"], "nota": t.get("nota"), "fuentes": list(t["fuentes"])}
        out["estado"] = "OK"
    else:
        out["testimonio"] = {"clase": None, "texto": "UNKNOWN · sin testimonio para este rumbo; no significa que no nieve"}
    emp = doc.get("empirico") or {}
    medidas = []
    if emp.get("estado") == "EXPERIMENTAL":
        for code in z.get("estaciones_xema") or []:
            e = (emp.get("estaciones") or {}).get(code) or {}
            if e.get("estado") != "OK":
                continue
            rel = (e.get("relativa") or {}).get(s)
            disc = [d for d in (e.get("contraste_modelo") or {}).get("discrepancias", []) if d.get("rumbo") == s]
            medidas.append({"estacion": code, "nombre": e.get("nombre"), "eficiencia_relativa": rel,
                            "dias": (e.get("dias") or {}).get(s), "spearman_modelo": (e.get("contraste_modelo") or {}).get("spearman"),
                            "discrepancia_modelo": disc[0]["tipo"] if disc else None})
    if medidas:
        out["medido"] = medidas
        if out["estado"] == "UNKNOWN" and any(m["eficiencia_relativa"] is not None for m in medidas):
            out["estado"] = "OK"
    reglas = [r for r in doc.get("reglas", []) if s in r.get("regimen", [])]
    if reglas:
        out["reglas"] = [r["id"] for r in reglas]          # texto y fuentes, una sola vez en resumen()
    return out


def resumen(doc: dict | None) -> dict:
    if doc is None:
        return {"estado": "UNKNOWN", "motivo": "falta src/pirineo_saber_local.json"}
    emp = doc.get("empirico") or {}
    return {"estado": doc.get("estado"), "version": doc.get("version"), "nota": doc.get("nota"),
            "zonas": len(doc["zonas"]), "fuentes": len(doc.get("fuentes") or {}),
            "empirico": {"estado": emp.get("estado"), "periodo": emp.get("periodo"), "generado": emp.get("generado")},
            "fuentes_detalle": doc.get("fuentes") or {},
            "reglas": [{"id": r["id"], "texto": r["texto"], "fuentes": r.get("fuentes", [])} for r in doc.get("reglas", [])],
            "contradicciones": doc.get("contradicciones", [])}


def selftest() -> None:
    assert [sector(x) for x in (0, 10, 20, 40, 70, 100, 135, 180, 230, 270, 292.5, 315, 337.5, 350)] == \
        ["N", "N", "N", "NE", "NE", "E", "SE", "S", "SW", "W", "WNW", "NW", "NNW", "N"]
    assert sector(None) is None and sector(float("nan")) is None
    doc = {"schema": 1, "sectores": list(SECTORES), "fuentes": {"f": {"autor": "x"}},
           "zonas": {"z": {"nombre": "Z", "puntos": ["p"], "estaciones_xema": ["E1"],
                           "testimonio": {"N": {"clase": "eficaz", "fuentes": ["f"]}}}},
           "reglas": [{"id": "r", "regimen": ["N"], "texto": "t"}],
           "empirico": {"estado": "EXPERIMENTAL", "estaciones": {"E1": {"estado": "OK", "nombre": "e",
                        "relativa": {"N": 1.8, "E": 0.5}, "dias": {"N": 100},
                        "contraste_modelo": {"spearman": 0.6, "discrepancias": [{"rumbo": "E", "tipo": "modelo_realce_estacion_poco"}]}}}}}
    a = lectura(doc, "p", 0)
    assert a["estado"] == "OK" and a["testimonio"]["clase"] == "eficaz" and a["medido"][0]["eficiencia_relativa"] == 1.8
    assert a["reglas"] == ["r"] and a["testimonio"]["fuentes"] == ["f"]
    b = lectura(doc, "p", 90)                 # sin testimonio, con medida
    assert b["testimonio"]["clase"] is None and b["estado"] == "OK" and b["medido"][0]["discrepancia_modelo"] == "modelo_realce_estacion_poco"
    c = lectura(doc, "p", 270)                # ni testimonio ni medida: UNKNOWN, no 'nulo'
    assert c["estado"] == "UNKNOWN" and c["testimonio"]["clase"] is None
    assert lectura(doc, "otro", 0)["estado"] == "UNKNOWN" and lectura(None, "p", 0)["estado"] == "UNKNOWN"
    assert lectura(doc, "p", None)["estado"] == "UNKNOWN"
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        for malo in ("[]", '{"schema": 1, "sectores": %s, "zonas": {"z": []}}' % json.dumps(list(SECTORES)),
                     '{"schema": 1, "sectores": %s, "zonas": {"z": {"puntos": [], "testimonio": {"N": "x"}}}}' % json.dumps(list(SECTORES))):
            f = Path(td) / "m.json"
            f.write_text(malo, encoding="utf-8")
            assert load(f) is None
    real = load()
    assert real is not None, "src/pirineo_saber_local.json no carga o tiene un testimonio sin fuente"
    import pirineo_orografia as oro
    puntos = set((oro.load() or {}).get("puntos", {}))
    for zid, z in real["zonas"].items():
        falta = [p for p in z["puntos"] if p not in puntos]
        assert not falta, f"zona {zid}: puntos inexistentes en el modelo de relieve: {falta}"


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    selftest()
    print("ok")
