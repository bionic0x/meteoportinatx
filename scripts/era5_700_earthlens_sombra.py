#!/usr/bin/env python3
"""Sombra: ERA5 a 700 hPa descargado con `earthlens` frente a la vía actual (`ecmwf-datastores`). EXPERIMENTAL.

Prueba acotada que decidió el titular el 16-12-2026 (docs/EARTHLENS-SOMBRA.md). No sustituye nada: compara, para un
mes cerrado, lo que descarga earthlens con lo que descarga hoy `scripts/era5_700_sondeo.py`, y emite un informe con
puertas PASS/FAIL. Solo se ejecuta a mano, en CI (`.github/workflows/era5-700-earthlens-sombra.yml`).

Licencia: `earthlens` es GPL-3.0-only. Se importa de forma perezosa, solo en `descargar`, se instala con versión fija
y solo los dos subpaquetes necesarios (`earthlens-core`, `earthlens-atmosphere[ecmwf]`) únicamente en ese flujo
(`scripts/requirements-earthlens-sombra.txt`) y nunca entra en `src/`, en `scripts/build.py` ni en la
web (lo comprueba `tests/test_era5_700_earthlens_sombra.py`). El informe lleva solo métricas, no datos ERA5 crudos.

    python scripts/era5_700_earthlens_sombra.py descargar --mes 2025-01 --staging /tmp/sombra
    python scripts/era5_700_earthlens_sombra.py comparar --legado L.nc --earthlens U.nc V.nc --out informe.json

Puertas (salida 0 solo si todas pasan; 2 si alguna falla):
  G1 MALLA       las celdas de la vía actual están en la de earthlens (earthlens ajusta la caja a 0,125°);
                 se detecta un desplazamiento de medio paso.
  G2 TIEMPOS     todos los instantes 00/12 UTC de la vía actual están en la de earthlens.
  G3 UNIDADES    misma escala de velocidad (detecta km/h o nudos frente a m/s).
  G4 CELDAS      |Δu| y |Δv| ≤ tolerancia en las celdas e instantes comunes.
  G5 DERIVADO    rumbo y velocidad de la media de caja (el producto que usan los contrastes) coinciden
                 cuando se promedia sobre las MISMAS celdas; informa de cuántos instantes se pudieron comparar.
  G6 HUECOS      earthlens no deja sin dato (valor ausente o celda ausente) una celda que la vía actual sí tiene.

Credenciales: CDSAPI_URL y CDSAPI_KEY del entorno; este script no las lee, imprime ni escribe.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import era5_700_sondeo as legado  # noqa: E402  (misma caja, variables y conversión a rumbo)

EARTHLENS_VERSION = "0.35.1"           # fijada: la de scripts/requirements-earthlens-sombra.txt
DATASET = legado.DATASET
VARIABLES_EL = ["u-component-of-wind", "v-component-of-wind"]
ATRIBUCION = ("Contains modified Copernicus Climate Change Service information {año}. "
              "ERA5 hourly data on pressure levels, Copernicus Climate Change Service (C3S) Climate Data Store.")
TOL_UV = 0.01          # m/s: el CDS empaqueta los NetCDF; diferencias de redondeo por debajo de esto
TOL_VEL = 0.011        # m/s en la media de caja (el sondeo redondea a 0,01)
TOL_RUMBO = 0.15       # grados (el sondeo redondea a 0,1); se amplía con la velocidad, ver _tol_rumbo
VEL_MIN_RUMBO = 1.0    # m/s: por debajo, el rumbo no está bien definido y no se compara
Q = 6                  # decimales para casar coordenadas


# ───────────────────────── núcleo de comparación (solo biblioteca estándar) ─────────────────────────
# Campo = {instante 'AAAA-MM-DDTHH': {(lat, lon): (u, v)}}, con None si falta el valor.

def _celdas(campo: dict) -> set:
    return set().union(*(set(c) for c in campo.values())) if campo else set()


def _paso(valores) -> float | None:
    v = sorted(set(valores))
    d = sorted(round(b - a, Q) for a, b in zip(v, v[1:]) if b - a > 1e-9)
    return d[len(d) // 2] if d else None


def _medio_paso(leg: set, cand: set) -> bool:
    """¿Las coordenadas de la vía actual quedan a medio paso de las de earthlens (píxel-área frente a píxel-punto)?"""
    for eje in (0, 1):
        a, b = sorted({c[eje] for c in leg}), sorted({c[eje] for c in cand})
        paso = _paso(b)
        if not a or not b or not paso:
            continue
        off = sorted(min(abs(x - y) for y in b) for x in a)[len(a) // 2]
        if abs(off - paso / 2) < max(1e-6, paso * 0.05):
            return True
    return False


def _media(campo_t: dict, celdas) -> tuple[float, float] | None:
    uu = [campo_t[c][0] for c in celdas if c in campo_t and campo_t[c][0] is not None and campo_t[c][1] is not None]
    vv = [campo_t[c][1] for c in celdas if c in campo_t and campo_t[c][0] is not None and campo_t[c][1] is not None]
    return (sum(uu) / len(uu), sum(vv) / len(vv)) if uu else None


def _tol_rumbo(vel: float) -> float:
    """Rumbo admisible: el redondeo del sondeo o el giro que produce un error TOL_UV en u y v, lo que sea mayor."""
    return max(TOL_RUMBO, math.degrees(math.atan(math.sqrt(2) * TOL_UV / max(vel, 1e-9))))


def _dif_rumbo(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def comparar(leg: dict, cand: dict) -> dict:
    """Puertas G1–G6. Devuelve {'veredicto', 'puertas': [...]} con métricas; nunca lanza por datos ausentes."""
    puertas = []

    def puerta(gid, ok, metricas, motivo):
        puertas.append({"puerta": gid, "estado": "PASS" if ok else "FAIL", "metricas": metricas, "motivo": motivo})
        return ok

    cl, cc = _celdas(leg), _celdas(cand)
    faltan = cl - cc
    medio = _medio_paso(cl, cc) if faltan else False
    g1 = puerta("G1_MALLA", bool(cl) and not faltan,
                {"celdas_actual": len(cl), "celdas_earthlens": len(cc), "celdas_actual_sin_par": len(faltan),
                 "paso_actual": [_paso(c[0] for c in cl), _paso(c[1] for c in cl)],
                 "paso_earthlens": [_paso(c[0] for c in cc), _paso(c[1] for c in cc)],
                 "medio_paso": medio},
                "sin celdas en la vía actual" if not cl else
                ("desplazamiento de medio paso (píxel-área frente a píxel-punto)" if medio else
                 f"{len(faltan)} celdas de la vía actual sin par en earthlens") if faltan else
                "todas las celdas de la vía actual están en earthlens")
    tl, tc = set(leg), set(cand)
    g2 = puerta("G2_TIEMPOS", bool(tl) and tl <= tc,
                {"instantes_actual": len(tl), "instantes_earthlens": len(tc), "sin_par": sorted(tl - tc)[:10]},
                "todos los instantes presentes" if tl and tl <= tc else "faltan instantes en earthlens")
    comunes = [(t, c) for t in sorted(tl & tc) for c in sorted(cl & cc) if c in leg[t] and c in cand[t]]
    pares = [(leg[t][c], cand[t][c]) for t, c in comunes
             if None not in leg[t][c] and None not in cand[t][c]]
    if not (g1 and g2) or not pares:
        puerta("G3_a_G6", False, {"pares": len(pares)}, "omitidas: sin malla o instantes comparables")
        return {"veredicto": "FAIL", "puertas": puertas}
    sa = sum(math.hypot(*a) for a, _ in pares)
    sb = sum(math.hypot(*b) for _, b in pares)
    ratio = sb / sa if sa > 1e-9 else 1.0
    escala = next((n for n, f in (("km/h frente a m/s", 3.6), ("nudos frente a m/s", 1.943844)) if
                   abs(ratio - f) < 0.02 * f or abs(ratio - 1 / f) < 0.02 / f), None)
    puerta("G3_UNIDADES", abs(ratio - 1) < 0.01, {"cociente_velocidad_media": round(ratio, 6), "sospecha": escala},
           "misma escala" if abs(ratio - 1) < 0.01 else f"escala distinta ({escala or 'factor desconocido'})")
    du = max(abs(a[0] - b[0]) for a, b in pares)
    dv = max(abs(a[1] - b[1]) for a, b in pares)
    rmse = math.sqrt(sum((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 for a, b in pares) / (2 * len(pares)))
    puerta("G4_CELDAS", du <= TOL_UV and dv <= TOL_UV,
           {"pares": len(pares), "max_du": round(du, 6), "max_dv": round(dv, 6), "rmse": round(rmse, 6), "tol": TOL_UV},
           "u y v coinciden celda a celda" if du <= TOL_UV and dv <= TOL_UV else "diferencias por encima de la tolerancia")
    peor_vel = peor_rumbo_exceso = peor_rumbo = 0.0
    n_rumbo = n_comp = 0
    sin_comparar = []
    for t in sorted(tl & tc):
        ma, mb = _media(leg[t], cl), _media(cand[t], cl)       # MISMAS celdas: las de la vía actual
        if ma is None or mb is None:
            sin_comparar.append(t)                              # se informa: nunca se cuenta como coincidencia
            continue
        n_comp += 1
        ra, rb = legado.a_sondeo(*ma), legado.a_sondeo(*mb)
        peor_vel = max(peor_vel, abs(ra[1] - rb[1]))
        if min(ra[1], rb[1]) >= VEL_MIN_RUMBO:
            n_rumbo += 1
            d = _dif_rumbo(ra[0], rb[0])
            peor_rumbo = max(peor_rumbo, d)
            peor_rumbo_exceso = max(peor_rumbo_exceso, d - _tol_rumbo(min(ra[1], rb[1])))
    caja_el = [_media(cand[t], cc) for t in sorted(tc)]
    caja_leg = [_media(leg[t], cl) for t in sorted(tl & tc)]
    sesgo_caja = None
    if caja_el and caja_leg and len(cc) != len(cl):
        # Informativo: lo que cambiaría la serie si se usara la caja ajustada de earthlens sin recortar.
        pares_caja = [(legado.a_sondeo(*a)[1], legado.a_sondeo(*b)[1]) for a, b in
                      zip(caja_leg, [_media(cand[t], cc) for t in sorted(tl & tc)]) if a and b]
        sesgo_caja = round(sum(b - a for a, b in pares_caja) / len(pares_caja), 3) if pares_caja else None
    ok5 = n_comp > 0 and peor_vel <= TOL_VEL and peor_rumbo_exceso <= 0
    puerta("G5_DERIVADO", ok5,
           {"max_dif_velocidad_ms": round(peor_vel, 4), "max_dif_rumbo_grados": round(peor_rumbo, 3),
            "instantes_comparados": n_comp, "instantes_comunes": len(tl & tc), "sin_comparar": sin_comparar[:10],
            "instantes_con_rumbo": n_rumbo, "sesgo_velocidad_si_caja_earthlens_sin_recortar_ms": sesgo_caja},
           "rumbo y velocidad del sondeo idénticos con las mismas celdas" if ok5 else
           "ningún instante comparable" if n_comp == 0 else "el producto derivado cambia")
    # Hueco = la vía actual tiene u y v y earthlens no: valor ausente o celda ausente en ese instante.
    huecos = sum(1 for t in sorted(tl & tc) for c, val in leg[t].items()
                 if None not in val and None in cand[t].get(c, (None, None)))
    puerta("G6_HUECOS", huecos == 0, {"celdas_que_pierden_dato": huecos},
           "sin huecos nuevos" if huecos == 0 else "earthlens deja sin dato celdas que la vía actual tiene")
    return {"veredicto": "PASS" if all(p["estado"] == "PASS" for p in puertas) else "FAIL", "puertas": puertas}


# ───────────────────────── lectura de NetCDF (numpy y netCDF4, solo en el flujo) ─────────────────────────

def lee_campo(paths: list[Path], nombres=("u", "v")) -> dict:
    """{instante: {(lat, lon): (u, v)}} a 00 y 12 UTC. Admite u y v en el mismo fichero o en ficheros separados."""
    import numpy as np
    from netCDF4 import Dataset, num2date
    comp: dict[str, dict] = {}
    for p in paths:
        with Dataset(p) as ds:
            tname = "valid_time" if "valid_time" in ds.variables else "time"
            tv = ds.variables[tname]
            fechas = num2date(tv[:], tv.units, only_use_cftime_datetimes=False)
            lat = [round(float(x), Q) for x in ds.variables["latitude"][:]]
            lon = [round(float(x), Q) for x in ds.variables["longitude"][:]]
            for n in nombres:
                if n not in ds.variables:
                    continue
                a = np.ma.filled(np.ma.asarray(ds.variables[n][:], float), np.nan)
                while a.ndim > 3:                       # quita la dimensión de nivel (uno solo)
                    a = a[:, 0]
                for i, f in enumerate(fechas):
                    if f.hour not in (0, 12):
                        continue
                    k = f"{f.year:04d}-{f.month:02d}-{f.day:02d}T{f.hour:02d}"
                    for j, la in enumerate(lat):
                        for m, lo in enumerate(lon):
                            x = float(a[i, j, m])
                            comp.setdefault(k, {}).setdefault((la, lo), {})[n] = None if math.isnan(x) else x
    return {t: {c: (d.get("u"), d.get("v")) for c, d in celdas.items()} for t, celdas in comp.items()}


# ───────────────────────── descargas (red; solo en el flujo manual) ─────────────────────────

def _mes(texto: str) -> tuple[int, int]:
    y, m = texto.split("-")
    return int(y), int(m)


def descarga_actual(y: int, m: int, destino: Path, max_min: float = 120) -> Path:
    """Misma petición que scripts/era5_700_sondeo.py, para un solo mes."""
    from ecmwf.datastores import Client
    cliente = Client(url=os.environ.get("CDSAPI_URL"), key=os.environ.get("CDSAPI_KEY"), progress=False)
    r = cliente.submit(DATASET, legado.peticion(y, (f"{m:02d}",)))
    t0 = time.monotonic()
    while r.status not in ("successful",) + legado.FALLIDOS:
        if (time.monotonic() - t0) / 60 > max_min:
            raise SystemExit(f"vía actual: tiempo agotado ({r.request_id})")
        time.sleep(30)
    if r.status != "successful":
        raise SystemExit(f"vía actual: {r.status} en el CDS")
    destino.mkdir(parents=True, exist_ok=True)
    out = destino / f"actual_{y:04d}{m:02d}.nc"
    r.download(str(out))
    return out


def descarga_earthlens(y: int, m: int, destino: Path) -> list[Path]:
    """Vía earthlens tipada (catálogo), sin agregación: en 0.35.1 el catálogo de niveles de presión asigna u100/v100 a
    u/v (earthlens/ecmwf/catalog/era5.yaml), y su agregación buscaría esas variables en el NetCDF."""
    from earthlens.earthlens import EarthLens            # GPL-3.0-only: import perezoso, solo aquí
    import calendar
    fin = calendar.monthrange(y, m)[1]
    area = legado.AREA                                    # [N, W, S, E]
    e = EarthLens(data_source="ecmwf", variables={DATASET: list(VARIABLES_EL)}, temporal_resolution="daily",
                  start=f"{y:04d}-{m:02d}-01", end=f"{y:04d}-{m:02d}-{fin:02d}",
                  lat_lim=[area[2], area[0]], lon_lim=[area[1], area[3]], path=str(destino / "earthlens"),
                  pressure_level=700)
    return [Path(p) for p in e.download(progress_bar=False, errors="raise")]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("descargar")
    d.add_argument("--mes", required=True, help="AAAA-MM, un mes cerrado")
    d.add_argument("--staging", required=True, type=Path, help="directorio efímero, fuera del repositorio")
    c = sub.add_parser("comparar")
    c.add_argument("--legado", required=True, type=Path, nargs="+")
    c.add_argument("--earthlens", required=True, type=Path, nargs="+")
    c.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "descargar":
        y, m = _mes(a.mes)
        rutas = {"actual": [str(descarga_actual(y, m, a.staging))],
                 "earthlens": [str(p) for p in descarga_earthlens(y, m, a.staging)]}
        (a.staging / "rutas.json").write_text(json.dumps(rutas, indent=1), encoding="utf-8")
        print(json.dumps(rutas, ensure_ascii=False, indent=1))
        return 0
    res = comparar(lee_campo(a.legado), lee_campo(a.earthlens))
    try:
        from importlib.metadata import version
        version_el = version("earthlens-core")
    except Exception:
        version_el = "UNKNOWN"
    informe = {"generado": datetime.now(timezone.utc).isoformat(), "dataset": DATASET, "nivel_hpa": 700,
               "caja_actual": legado.AREA, "earthlens": version_el, "earthlens_fijada": EARTHLENS_VERSION,
               "atribucion": ATRIBUCION.format(año=datetime.now(timezone.utc).year),
               "nota": "solo métricas; ningún dato ERA5 crudo. Experimental: no retira la vía actual.", **res}
    a.out.write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
    for p in res["puertas"]:
        print(f"[{p['estado']}] {p['puerta']}: {p['motivo']}")
    print(f"VEREDICTO={res['veredicto']} ({a.out})")
    return 0 if res["veredicto"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
