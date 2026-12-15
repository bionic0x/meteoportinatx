#!/usr/bin/env python3
"""Contraste independiente del experimento de recalibración del relieve con nivosas de Météo-France.

Estas estaciones no sirvieron para formular la hipótesis (menos humedad NE/E, caída lenta de la nieve con
WNW–N) ni para elegir los valores: el ajuste solo usó las cuatro XEMA del dominio. Aquí no se ajusta nada;
se evalúan configuraciones fijadas de antemano.

Nieve: espesor total diario a las 06 UTC (NEIGETOT06, QUOT «autres-parametres» de los departamentos 66 y 09).
El aumento entre las 06 UTC de d−1 y las de d (centrado hacia las 18 UTC de d−1) se asigna al rumbo del día d,
que es la media de los sondeos de las 12 UTC de d−1 y las 00 y 12 UTC de d (centrada hacia las 00 UTC de d).
Se publica también, como sensibilidad, el aumento de d a d+1 asignado al día d.

Uso (fuera de CI; necesita numpy, tifffile e imagecodecs):
  python3 scripts/contraste_independiente_relieve.py --dem-dir DIR_GLO90 --nieve-dir DIR_Q_AUTRES [--sondeos bcn700.json]
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import gzip
import hashlib
import importlib.util
import io
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "datos" / "experimentos" / "contraste-nivosas-2026-12.json"

spec = importlib.util.spec_from_file_location("exp", ROOT / "scripts" / "experimento_recalibracion_relieve.py")
exp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exp)
efi = exp.efi

# Nivosas y estaciones con espesor de Météo-France a ≤3,6 km de un punto del modelo, dentro del dominio.
NIVOSAS = {
    "66067402": ("Puigmal (nivosa, 2461 m)", "puigmal"),
    "66204400": ("Canigou (nivosa, 2160 m)", "canigo"),
    "66082004": ("Formiguères (1495 m)", "est_formigueres"),
    "66004401": ("Les Angles (2108 m)", "les_angles"),
    "66124402": ("Font-Romeu Galinera (2144 m)", "est_font_romeu"),
}
# Configuraciones fijadas antes de mirar estas estaciones (docs/EXPERIMENTO-RECALIBRACION-RELIEVE.md).
CONFIGS = {
    "actual": (1.0, 1.0, 1000.0),
    "prudente": (0.75, 0.5, 2000.0),
    "elegida": (0.1, 0.5, 2500.0),
    # Las ocho esquinas del rango candidato NE ×0,1–0,25, E ×0,35–0,5, τf 2000–2500 s (la elegida es una).
    **{f"rango_ne{ne}_e{e}_tau{int(tf)}".replace(".", ","): (ne, e, tf)
       for ne in (0.1, 0.25) for e in (0.35, 0.5) for tf in (2000.0, 2500.0) if (ne, e, tf) != (0.1, 0.5, 2500.0)},
}


def lee_nieve(nieve_dir: str) -> dict[str, dict[str, float]]:
    out = {k: {} for k in NIVOSAS}
    for f in sorted(glob.glob(str(Path(nieve_dir) / "Q_*autres*.csv.gz"))):
        for r in csv.DictReader(io.StringIO(gzip.decompress(Path(f).read_bytes()).decode("utf-8")), delimiter=";"):
            k = r["NUM_POSTE"].strip()
            v = r.get("NEIGETOT06", "").strip()
            if k in out and v and r["AAAAMMJJ"] >= "20091101":
                d = r["AAAAMMJJ"]
                out[k][f"{d[:4]}-{d[4:6]}-{d[6:]}"] = float(v)
    return out


def desfasa(esp: dict[str, float]) -> dict[str, float]:
    """Sensibilidad: esp'[d] = espesor a las 06 UTC de d+1, para asignar el aumento d→d+1 al rumbo del día d."""
    out = {}
    for d, v in esp.items():
        prev = (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat()
        out[prev] = v
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dem-dir", required=True)
    ap.add_argument("--nieve-dir", required=True)
    ap.add_argument("--sondeos")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    oro = json.loads((ROOT / "src" / "pirineo_orografia.json").read_text(encoding="utf-8"))["puntos"]
    sondeos = ({k: tuple(v) for k, v in json.loads(Path(a.sondeos).read_text()).items()} if a.sondeos
               else efi.descarga_sondeos("2009-10-31"))
    flujo = efi.flujo_diario(sondeos)
    nieve = lee_nieve(a.nieve_dir)
    lats, lons, z = exp.dem_grid(a.dem_dir)
    dx = exp.DOMAIN["step"] * 111320 * math.cos(math.radians(42.5))
    dy = exp.DOMAIN["step"] * 111320
    taus = sorted({c[2] for c in CONFIGS.values()} | {exp.TAU_BASE})
    base = {}
    for d in exp.DIRS:
        for tf in (taus if d in exp.NIEVE_FRIA else (exp.TAU_BASE,)):
            _, hw = exp.cw_hw(d, 1.0, 1.0)
            f = exp.smith_barstad(z, dx, dy, d, 1.0, hw, tf)
            base[(d, tf)] = {p: exp.bilinear(lats, lons, f, oro[p]["lat"], oro[p]["lon"]) for _, p in NIVOSAS.values()}

    def p16(punto, f_ne, f_e, tau_f):
        return [exp.cw_hw(d, f_ne, f_e)[0] * base[(d, tau_f if d in exp.NIEVE_FRIA else exp.TAU_BASE)][punto] for d in exp.DIRS]

    estaciones, filas = {}, {}
    for k, (nombre, punto) in NIVOSAS.items():
        ef = efi.eficiencia(nieve[k], flujo)
        ef1 = efi.eficiencia(desfasa(nieve[k]), flujo)
        estaciones[k] = {"nombre": nombre, "punto": punto, "dias_con_espesor": len(nieve[k]), **ef}
        if ef["estado"] != "OK" or sum(ef["dias"].values()) < 300:
            estaciones[k]["estado"] = "UNKNOWN"
            estaciones[k]["motivo"] = "menos de 300 días con espesor y sondeo"
            continue
        filas[k] = {n: exp.rho(ef["relativa"], p16(punto, *c)) for n, c in CONFIGS.items()}
        estaciones[k]["sensibilidad_un_dia_despues"] = {n: exp.rho(ef1["relativa"], p16(punto, *c)) for n, c in CONFIGS.items()} \
            if ef1["estado"] == "OK" else None

    def media(vals):
        v = [x for x in vals if x is not None]
        return round(sum(v) / len(v), 3) if v else None

    res = {
        "estado": "EXPERIMENTAL", "no_aplicado": "src/pirineo_orografia.json no se modifica; aquí no se ajusta nada",
        "generado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "sha256_datos": hashlib.sha256(json.dumps([sondeos, nieve], sort_keys=True).encode()).hexdigest()[:16],
        "configuraciones": {n: {"f_ne": c[0], "f_e": c[1], "tau_f": c[2]} for n, c in CONFIGS.items()},
        "rho_por_estacion": filas,
        "media": {n: media(filas[k][n] for k in filas) for n in CONFIGS},
        "media_un_dia_despues": {n: media(estaciones[k]["sensibilidad_un_dia_despues"][n] for k in filas
                                          if estaciones[k].get("sensibilidad_un_dia_despues")) for n in CONFIGS},
        "estaciones": estaciones,
        "limites": ["el rumbo sigue siendo el del sondeo de Barcelona (ERA5 a 700 hPa requiere clave del CDS)",
                    "Les Angles y Font-Romeu Galinera tienen series cortas",
                    "las nivosas de cresta (Puigmal, Canigou) pierden nieve por viento",
                    "Formiguères ya estaba en el control de precipitación, aquí se usa su espesor"],
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("rho_por_estacion", "media", "media_un_dia_despues")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
