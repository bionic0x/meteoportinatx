#!/usr/bin/env python3
"""Añade a src/pirineo_orografia.json el abrigo por rumbo de procedencia (16 sectores) de cada punto.

Solo biblioteca estándar. Lee `docs/datos/sepi-geo01/exposure_by_sector.csv` (SEPI-GEO-01, variante V3 = Copernicus GLO-30
nativo, hasta 20 km a barlovento, calculado con `geo_terrain_core.directional_exposure`) y escribe por punto:
  - abrigo_grados[16]: elevación angular máxima del relieve a barlovento (≥ 0), por rumbo 0, 22,5 ... 337,5°;
  - barrera_m[16]: altura del obstáculo más alto a barlovento sobre el punto.
Un punto sin filas completas en la tabla (p. ej. Mauri y Llaret, no incluidos en GEO-01) no recibe campos: UNKNOWN, nunca 0.
Es geometría del relieve, no viento previsto ni medido. Uso: python3 scripts/build_abrigo_sector.py
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "docs" / "datos" / "sepi-geo01" / "exposure_by_sector.csv"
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
        s.pop("abrigo_grados", None)
        s.pop("barrera_m", None)
        sec = por_punto.get(pid, {})
        if all(d in sec for d in SECTORES):
            s["abrigo_grados"] = [round(sec[d][0], 1) for d in SECTORES]
            s["barrera_m"] = [round(sec[d][1]) for d in SECTORES]
            n += 1
    doc["abrigo"] = {"fuente": f"SEPI-GEO-01, {VARIANTE} (Copernicus GLO-30 nativo), exposure_by_sector.csv", "max_dist_m": 20000,
                     "puntos": n, "nota": "geometría del relieve a barlovento, no viento previsto ni medido; sin calibrar (HIPÓTESIS)"}
    JSON_OUT.write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"abrigo por sector: {n}/{len(doc['puntos'])} puntos")


if __name__ == "__main__":
    main()
