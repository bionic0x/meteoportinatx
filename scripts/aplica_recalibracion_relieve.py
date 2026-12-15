#!/usr/bin/env python3
"""Aplica a src/pirineo_orografia.json la recalibración del relieve de diciembre de 2026, sin rehacer el resto.

Cambios (docs/EXPERIMENTO-RECALIBRACION-RELIEVE.md, configuración «elegida», fijada antes del contraste independiente):
  - Cw del NE ×0,1 y del E ×0,5 (SECTOR_MOIST de build_orografia_pirineo.py).
  - τf = 2500 s con flujos de WNW a N (292,5°, 315°, 337,5° y 0°): derrame de la nieve a sotavento.

Solo cambian `p_oro_mmh` y `p_oro_residual_mmh` de puntos y muestras de carretera, y los metadatos del modelo.
  - Direcciones en las que solo cambia Cw: el campo es lineal en Cw (el recorte a ≥0 es punto a punto), así que el
    valor nuevo es el antiguo × Cw_nuevo/Cw_antiguo, exacto y sin depender del DEM.
  - Direcciones con τf nuevo (Cw sin cambio): se suma al valor antiguo la diferencia entre Smith y Barstad con τf nuevo
    y con τf antiguo, calculada sobre el mismo DEM que usó cada campo (GLO-90 muestreado a 0,01° para el relieve
    completo; GLO-30 promediado menos la orografía del ECMWF, guardada en el JSON, para el residual).
CPI, ascenso, abrigo, barreras y carreteras no cambian. Se niega a ejecutarse dos veces.

Uso (fuera de CI; numpy, tifffile, imagecodecs y rasterio):
  python3 scripts/aplica_recalibracion_relieve.py --glo90 $SEPI_DATA/terrain/copernicus-glo90 --glo30 $SEPI_DATA/terrain/copernicus-glo30
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_orografia_pirineo as bo  # noqa: E402
import build_relieve_residual as br  # noqa: E402

JSON = ROOT / "src" / "pirineo_orografia.json"
DOC = "docs/EXPERIMENTO-RECALIBRACION-RELIEVE.md"
# Parámetros con los que se generó la tabla de noviembre de 2026.
PREV_MOIST = {0: (0.0030, 1800), 45: (0.0035, 2000), 90: (0.0060, 2500), 135: (0.0070, 3000),
              180: (0.0065, 3000), 225: (0.0060, 3000), 270: (0.0040, 2500), 315: (0.0035, 2000)}
PREV_TAU_F = 1000.0


def interp(sec, d):
    a = (d // 45) * 45 % 360
    b = (a + 45) % 360
    f = (d - (d // 45) * 45) / 45
    return sec[int(a)][0] + (sec[int(b)][0] - sec[int(a)][0]) * f, sec[int(a)][1] + (sec[int(b)][1] - sec[int(a)][1]) * f


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--glo90", required=True, help="teselas Copernicus GLO-90 (scripts/fetch_dem_pirineo.py)")
    ap.add_argument("--glo30", required=True, help="teselas Copernicus GLO-30")
    ap.add_argument("--json", default=str(JSON))
    a = ap.parse_args()
    doc = json.loads(Path(a.json).read_text(encoding="utf-8"))
    if "calibracion" in doc["modelo"]:
        raise SystemExit("la recalibración ya está aplicada")

    spec = importlib.util.spec_from_file_location("exp", ROOT / "scripts" / "experimento_recalibracion_relieve.py")
    exp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exp)
    lats, lons, z90 = exp.dem_grid(a.glo90)
    la30, lo30, z30 = br.dem_001(Path(a.glo30))
    nodos = doc["relieve_residual"]["orografia_modelo_nodos_m"]
    nla = sorted({float(k.split(",")[0]) for k in nodos})
    nlo = sorted({float(k.split(",")[1]) for k in nodos})
    zs = np.array([[nodos[f"{x},{y}"] for y in nlo] for x in nla], float)
    resid = z30 - br.interp_malla(np.array(nla), np.array(nlo), zs, la30, lo30)
    dx = bo.DOMAIN["step"] * 111320 * math.cos(math.radians(42.5))
    dy = bo.DOMAIN["step"] * 111320

    muestras = list(doc["puntos"].values()) + [s for r in doc["carreteras"].values() for s in r["muestras"]]
    delta_full, delta_res, factor = {}, {}, {}
    for i, d in enumerate(bo.DIRS):
        cw_old, hw = interp(PREV_MOIST, d)
        cw_new, hw_new = bo.moisture(d)
        assert hw == hw_new, d
        if bo.tau_f(d) == PREV_TAU_F:
            factor[i] = cw_new / cw_old
            continue
        assert cw_new == cw_old, d                     # en las direcciones con τf nuevo no cambia Cw
        fn = bo.smith_barstad(z90, dx, dy, d, bo.U_REF, cw_old, hw, tf=bo.tau_f(d))
        fo = bo.smith_barstad(z90, dx, dy, d, bo.U_REF, cw_old, hw, tf=PREV_TAU_F)
        rn = br.sb_con_signo(resid, dx, dy, d, bo.U_REF, cw_old, hw, tf=bo.tau_f(d))
        ro = br.sb_con_signo(resid, dx, dy, d, bo.U_REF, cw_old, hw, tf=PREV_TAU_F)
        delta_full[i] = [bo.bilinear(lats, lons, fn, s["lat"], s["lon"]) - bo.bilinear(lats, lons, fo, s["lat"], s["lon"])
                         for s in muestras]
        delta_res[i] = [bo.bilinear(la30, lo30, rn, s["lat"], s["lon"]) - bo.bilinear(la30, lo30, ro, s["lat"], s["lon"])
                        for s in muestras]
    for k, s in enumerate(muestras):
        for campo, delta in (("p_oro_mmh", delta_full), ("p_oro_residual_mmh", delta_res)):
            v = s[campo]
            s[campo] = [round(v[i] * factor[i], 2) if i in factor else round(max(0.0, v[i] + delta[i][k]), 2)
                        for i in range(len(v))]

    m = doc["modelo"]
    m.pop("tau_s", None)
    m["tau_c_s"] = bo.TAU
    m["tau_f_s"] = {str(d): bo.tau_f(d) for d in bo.DIRS}
    m["humedad_por_sector"] = {str(k): {"Cw": v[0], "Hw_m": v[1]} for k, v in bo.SECTOR_MOIST.items()}
    m["calibracion"] = {
        "fecha": "2026-12-15", "documento": DOC,
        "cambios": "Cw NE ×0,1 y E ×0,5; τf 2500 s en 292,5°–0° (antes Cw NE 0,0035, E 0,006 y τf 1000 s en todas)",
        "metodo": "p_oro y p_oro_residual: factor exacto de Cw donde solo cambia Cw; diferencia de Smith y Barstad "
                  "(τf nuevo − τf antiguo) donde cambia τf; el resto de la tabla no se rehace",
        "validacion": "orden de rumbos (Spearman): XEMA dejando una estación fuera 0,76→0,90; precipitación "
                      "Météo-France 14 estaciones −0,07→0,14; espesor Météo-France 5 estaciones 0,41→0,49",
        "estado": "HIPÓTESIS con apoyo independiente débil a moderado; seguimiento en el invierno 2026–27"}
    doc["relieve_residual"]["parametros"] = ("los de build_orografia_pirineo.py (U = 14 m/s, Cw/Hw por sector, "
                                             "τf por dirección; recalibración de diciembre de 2026)")
    Path(a.json).write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"{len(muestras)} muestras actualizadas; factores Cw {sorted({round(f, 3) for f in factor.values()})}")


if __name__ == "__main__":
    main()
