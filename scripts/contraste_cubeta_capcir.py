#!/usr/bin/env python3
"""Contraste de la cubeta fría de las bases del Capcir (EN_CONTRASTE) con mínimas observadas.

    python3 scripts/contraste_cubeta_capcir.py observado.csv docs/datos/previsiones/*/prevision.json

`observado.csv`: `noche,estacion,tmin_obs_c,fuente` (noche = fecha de la tarde en que empieza, como en F3;
estacion = slug de F3, p. ej. les-angles o formigueres; fuente = estación de Météo-France u otra, con su
identificador). Para cada noche usa la emisión más reciente anterior a esa noche (sin mirar al futuro) y compara
la mediana de la mínima del modelo (`tmin_modelo_p50`) y la de cubeta (`tmin_cubeta_p50_p10[0]`) con la observada.

Criterio para proponer pasar un punto de EN_CONTRASTE a calibrable (HIPÓTESIS, decide el titular): al menos 20
noches, y el error absoluto medio de la cubeta menor que el del modelo en 0,5 °C o más. Sin eso: SIN_DECISION.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

N_MIN, MEJORA_MIN_C = 20, 0.5


def contrastar(obs: list[dict], previsiones: list[dict]) -> dict:
    previsiones = sorted(previsiones, key=lambda p: p.get("emitido_utc", ""))
    por_est: dict[str, dict] = {}
    for r in obs:
        try:
            y = float(r["tmin_obs_c"])
        except (TypeError, ValueError):
            continue
        prev = [p for p in previsiones if p.get("emitido_utc", "")[:16] < f"{r['noche']}T17:00"]   # antes de empezar la noche
        if not prev:
            continue
        c = ((prev[-1].get("estaciones", {}).get(r["estacion"]) or {}).get("cubeta_base") or {})
        if isinstance(c, dict) and "noches" in c:
            c = c["noches"]                                   # base anclada a la superficie del modelo
        c = c.get(r["noche"]) if isinstance(c, dict) else None
        if not isinstance(c, dict) or c.get("tmin_modelo_p50") is None or not c.get("tmin_cubeta_p50_p10"):
            continue
        s = por_est.setdefault(r["estacion"], {"n": 0, "mae_modelo": 0.0, "mae_cubeta": 0.0,
                                               "sesgo_modelo": 0.0, "sesgo_cubeta": 0.0})
        tm, tc = c["tmin_modelo_p50"], c["tmin_cubeta_p50_p10"][0]
        s["n"] += 1
        s["mae_modelo"] += abs(tm - y)
        s["mae_cubeta"] += abs(tc - y)
        s["sesgo_modelo"] += tm - y
        s["sesgo_cubeta"] += tc - y
    for s in por_est.values():
        for k in ("mae_modelo", "mae_cubeta", "sesgo_modelo", "sesgo_cubeta"):
            s[k] = round(s[k] / s["n"], 2)
        ok = s["n"] >= N_MIN and s["mae_modelo"] - s["mae_cubeta"] >= MEJORA_MIN_C
        s["propuesta"] = "PROPONER_CALIBRABLE" if ok else "SIN_DECISION"
    return {"estaciones": por_est, "criterio": f"≥ {N_MIN} noches y mejora del MAE ≥ {MEJORA_MIN_C} °C (HIPÓTESIS)"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("observado", type=Path)
    ap.add_argument("previsiones", type=Path, nargs="+")
    a = ap.parse_args(argv)
    with a.observado.open(encoding="utf-8", newline="") as fh:
        obs = list(csv.DictReader(fh))
    prevs = [json.loads(p.read_text(encoding="utf-8")) for p in a.previsiones]
    print(json.dumps(contrastar(obs, prevs), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
