#!/usr/bin/env python3
"""Añade a src/pirineo_orografia.json el abrigo por rumbo de procedencia (16 sectores) de cada punto.

Solo biblioteca estándar. Lee `docs/datos/sepi-geo01/exposure_by_sector.csv` (SEPI-GEO-01, variante V3 = Copernicus GLO-30
nativo, hasta 20 km a barlovento, calculado con `geo_terrain_core.directional_exposure`) y escribe por punto:
  - abrigo_grados[16]: elevación angular máxima del relieve a barlovento (≥ 0), por rumbo 0, 22,5 ... 337,5°;
  - barrera_m[16]: altura del obstáculo más alto a barlovento sobre el punto.
Un punto sin filas completas en la tabla (p. ej. Mauri y Llaret, no incluidos en GEO-01) no recibe campos: UNKNOWN, nunca 0.

Ampliación (`exposure_extra.csv`, `build_abrigo_extra.py`, mismo método V3):
  - `cimas`: cimas de referencia para el viento en las líneas de remonte, con su estación asociada;
  - `abrigo_grados`/`barrera_m` en cada muestra de `carreteras` que tenga los 16 rumbos completos.
También escribe los túneles (`tuneles`) que evitan un puerto: tramo de la vía por el puerto sustituido por el túnel.
Es geometría del relieve, no viento previsto ni medido. Uso: python3 scripts/build_abrigo_sector.py
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "docs" / "datos" / "sepi-geo01" / "exposure_by_sector.csv"
CSV_EXTRA = ROOT / "docs" / "datos" / "sepi-geo01" / "exposure_extra.csv"
# Cima de referencia para el viento de cada estación (punto existente o cima de `exposure_extra.csv`)
CIMA_DE_ESTACION = {"est_masella": "tossa_alp", "est_la_molina": "tossa_alp", "est_gv_pas": "envalira",
                    "est_gv_soldeu": "tossa_espiolets", "est_font_romeu": "roc_calma", "est_pyrenees2000": "roc_calma",
                    "est_les_angles": "roc_aude"}
CIMAS = {"roc_calma": ("Roc de la Calma (Font-Romeu)", 42.5355366, 2.0185031, 2213),
         "roc_aude": ("Roc d'Aude (Les Angles)", 42.5736774, 2.0410218, 2325),
         "tossa_espiolets": ("Tossa dels Espiolets (Grandvalira)", 42.5545972, 1.6535877, 2467)}
# Bases de estación del Capcir donde la cubeta se calcula EN_CONTRASTE (no calibrada) hasta compararla con Météo-France
CUBETA_CANDIDATA = ("est_les_angles", "est_formigueres")
# Túneles (OpenStreetMap, vías tunnel=yes; extremos aproximados de su caja): la vía por el puerto entre las dos bocas
TUNELES = {"cg2": [{"nombre": "Túnel d'Envalira", "bocas": [[42.5468, 1.6995], [42.5442, 1.7331]]}],
           "rn20_puymorens": [{"nombre": "Tunnel du Puymorens", "bocas": [[42.5854, 1.7968], [42.5411, 1.8244]]}]}


def _leer_extra():
    """{punto: {sector: (ángulo, barrera)}} de exposure_extra.csv (V3). Vacío si no existe."""
    out: dict[str, dict[float, tuple[float, float]]] = {}
    if not CSV_EXTRA.exists():
        return out
    with CSV_EXTRA.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["clase"] == "control":
                continue
            try:
                a, b = float(r["angulo_abrigo_grados"]), float(r["barrera_m"])
            except ValueError:
                continue
            if math.isfinite(a) and math.isfinite(b) and a >= 0 and b >= 0:
                out.setdefault(r["punto"], {})[float(r["sector_procedencia"])] = (a, b)
    return out


def _km_mas_cercano(muestras, lat, lon):
    return min(muestras, key=lambda m: math.hypot((m["lat"] - lat) * 111.3, (m["lon"] - lon) * 82.0))["km"]
JSON_OUT = ROOT / "src" / "pirineo_orografia.json"
VARIANTE = "V3"
SECTORES = [k * 22.5 for k in range(16)]


def main() -> None:
    por_punto: dict[str, dict[float, tuple[float, float]]] = {}
    with CSV.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["variante"] != VARIANTE:
                continue
            try:
                a, b = float(r["angulo_abrigo_grados"]), float(r["barrera_m"])
            except ValueError:
                continue                                  # vacío = desconocido
            if math.isfinite(a) and math.isfinite(b) and a >= 0 and b >= 0:
                por_punto.setdefault(r["punto"], {})[float(r["sector_procedencia"])] = (a, b)
    doc = json.loads(JSON_OUT.read_text(encoding="utf-8"))
    n = 0
    for pid, s in doc["puntos"].items():
        if s.get("dominio_relieve") == "oeste":        # abrigo calculado por build_orografia_oeste.py (mismo método V3)
            continue
        s.pop("abrigo_grados", None)
        s.pop("barrera_m", None)
        sec = por_punto.get(pid, {})
        if all(d in sec for d in SECTORES):
            s["abrigo_grados"] = [round(sec[d][0], 1) for d in SECTORES]
            s["barrera_m"] = [round(sec[d][1]) for d in SECTORES]
            n += 1
    extra = _leer_extra()
    cimas, n_mu = {}, 0
    for cid, (nombre, la, lo, alt) in CIMAS.items():
        sec = extra.get(cid, {})
        if all(d in sec for d in SECTORES):
            cimas[cid] = {"nombre": nombre, "lat": la, "lon": lo, "alt_ref": alt,
                          "abrigo_grados": [round(sec[d][0], 1) for d in SECTORES],
                          "barrera_m": [round(sec[d][1]) for d in SECTORES]}
    for rid, r in doc["carreteras"].items():
        for i, m in enumerate(r["muestras"]):
            m.pop("abrigo_grados", None)
            m.pop("barrera_m", None)
            sec = extra.get(f"{rid}#{i}", {})
            if all(d in sec for d in SECTORES):
                m["abrigo_grados"] = [round(sec[d][0], 1) for d in SECTORES]
                m["barrera_m"] = [round(sec[d][1]) for d in SECTORES]
                n_mu += 1
        r.pop("tuneles", None)
        for t in TUNELES.get(rid, []):
            kms = sorted(_km_mas_cercano(r["muestras"], la, lo) for la, lo in t["bocas"])
            r.setdefault("tuneles", []).append({"nombre": t["nombre"], "km_puerto_evitado": kms,
                                                "fuente": "OpenStreetMap (tunnel=yes); bocas aproximadas"})
    for pid, p in doc["puntos"].items():
        p.pop("cubeta_candidata", None)
        if pid in CUBETA_CANDIDATA:
            p["cubeta_candidata"] = True
    doc["cimas"] = cimas
    doc["cima_de_estacion"] = {e: c for e, c in CIMA_DE_ESTACION.items() if c in cimas or c in doc["puntos"]}
    doc["abrigo"] = {"fuente": f"SEPI-GEO-01, {VARIANTE} (Copernicus GLO-30 nativo), exposure_by_sector.csv + exposure_extra.csv",
                     "max_dist_m": 20000, "puntos": n, "cimas": len(cimas), "muestras_carretera": n_mu,
                     "nota": "geometría del relieve a barlovento, no viento previsto ni medido; sin calibrar (HIPÓTESIS)"}
    JSON_OUT.write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"abrigo por sector: {n}/{len(doc['puntos'])} puntos, {len(cimas)} cimas, {n_mu} muestras de carretera")


if __name__ == "__main__":
    main()
