#!/usr/bin/env python3
"""Experimento de recalibración del relieve (Smith y Barstad): NO modifica src/pirineo_orografia.json.

Pregunta: ¿mejora el orden de rumbos del modelo frente a lo medido si (a) se rebaja la humedad Cw de los
sectores NE (45°) y E (90°) y (b) se alarga el tiempo de caída τf con flujos de WNW a N (nieve fría, que
cae a ~1 m/s y deriva a sotavento: derrame o «spillover»)?

Datos:
  - Ajuste: eficiencia XEMA por rumbo de las cuatro estaciones del dominio (bloque `empirico` de
    src/pirineo_saber_local.json: Malniu, Cadí Nord, Núria, Ulldeter).
  - Validación espacial: dejar una estación fuera (LOSO) — se elige la combinación con las otras tres
    y se evalúa en la que falta.
  - Control independiente, nunca usado en el ajuste: precipitación diaria de Météo-France (QUOT RR,
    departamentos 09 y 66) en estaciones a ≤3 km de un punto del modelo, con el mismo rumbo a 700 hPa
    del sondeo de Barcelona, noviembre–abril 2009–2024.

Métrica: Spearman entre la eficiencia medida por rumbo (10 rumbos) y el forzamiento del modelo promediado
en el mismo grupo de direcciones. Mide el ORDEN de los rumbos en cada estación, no cantidades.

Uso (fuera de CI; necesita numpy y tifffile):
  SEPI_DATA=$HOME/sepi-data python scripts/fetch_dem_pirineo.py --download
  python3 scripts/experimento_recalibracion_relieve.py --dem-dir $HOME/sepi-data/terrain/copernicus-glo90 \
      --mf-dir DIR_CON_Q_66_Y_Q_09 [--sondeos bcn700.json]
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
import itertools
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "datos" / "experimentos" / "recalibracion-relieve-2026-12.json"


def _mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


efi = _mod("efi", ROOT / "scripts" / "saber_local_eficiencia.py")

DOMAIN = {"lat_s": 42.15, "lat_n": 43.05, "lon_w": 1.15, "lon_e": 2.65, "step": 0.01}
DIRS = [i * 22.5 for i in range(16)]
U_REF, NM, TAU_C, TAU_BASE = 14.0, 0.004, 1000.0, 1000.0
SECTOR_MOIST = {0: (0.0030, 1800), 45: (0.0035, 2000), 90: (0.0060, 2500), 135: (0.0070, 3000),
                180: (0.0065, 3000), 225: (0.0060, 3000), 270: (0.0040, 2500), 315: (0.0035, 2000)}
NIEVE_FRIA = (292.5, 315.0, 337.5, 0.0)          # direcciones donde se prueba τf largo (WNW a N)
TAU_F_MAX_FISICO = 2500.0                         # copos a ~1 m/s desde ~2,5 km sobre la cresta (informe: 2000–2500 s)
REJILLA = {"f_ne": (1.0, 0.75, 0.5, 0.35, 0.25, 0.15, 0.1, 0.05, 0.02), "f_e": (1.0, 0.75, 0.5, 0.35, 0.25, 0.15),
           "tau_f": (1000.0, 1500.0, 2000.0, 2500.0, 3000.0, 3500.0)}
# Estaciones Météo-France de control: a ≤3 km del punto del modelo y ≥2200 días con RR desde nov-2009.
MF_CONTROL = {
    "09023002": ("Ascou-Lavail", "ascou"), "09078002": ("Carcanières", "querigut"), "09139001": ("L'Hospitalet", "hospitalet"),
    "09206400": ("Mont d'Olmes", "mont_fourcat"), "09220001": ("Orlu", "orlu"), "09283002": ("Savignac (Ax)", "ax"),
    "09306001": ("Tarascon", "tarascon"), "09328001": ("Verdun", "les_cabannes"), "66062001": ("Dorres", "ur"),
    "66082004": ("Formiguères", "est_formigueres"), "66095001": ("Latour-de-Carol", "latour_carol"),
    "66117001": ("Mont-Louis", "mont_louis"), "66181001": ("Sainte-Léocadie", "err"), "66202001": ("Targasonne", "targasonne"),
}


def dem_grid(tile_dir: str):
    """Malla de 0,01° muestreada (bilineal) sobre las teselas Copernicus GLO-90 (pixel-is-area)."""
    import tifffile
    lats = np.round(np.arange(DOMAIN["lat_s"], DOMAIN["lat_n"] + 1e-9, DOMAIN["step"]), 4)
    lons = np.round(np.arange(DOMAIN["lon_w"], DOMAIN["lon_e"] + 1e-9, DOMAIN["step"]), 4)
    z = np.full((len(lats), len(lons)), np.nan)
    for f in sorted(glob.glob(str(Path(tile_dir) / "*.tif"))):
        t = tifffile.TiffFile(f)
        p = t.pages[0]
        a = p.asarray().astype(float)
        rx, ry, _ = p.tags[33550].value
        lon0, lat0 = p.tags[33922].value[3], p.tags[33922].value[4]
        ny, nx = a.shape
        for i, la in enumerate(lats):
            fy = (lat0 - la) / ry - 0.5
            if not (-0.5 <= fy <= ny - 0.5):
                continue
            fy = min(max(fy, 0.0), ny - 1.0)               # borde de tesela: medio píxel, se ancla al centro
            iy = min(int(fy), ny - 2)
            ty = fy - iy
            for j, lo in enumerate(lons):
                fx = (lo - lon0) / rx - 0.5
                if not (-0.5 <= fx <= nx - 0.5):
                    continue
                fx = min(max(fx, 0.0), nx - 1.0)
                ix = min(int(fx), nx - 2)
                tx = fx - ix
                z[i, j] = ((1 - ty) * (1 - tx) * a[iy, ix] + (1 - ty) * tx * a[iy, ix + 1]
                           + ty * (1 - tx) * a[iy + 1, ix] + ty * tx * a[iy + 1, ix + 1])
    if np.isnan(z).any():
        raise SystemExit("faltan teselas para cubrir el dominio")
    return lats, lons, np.clip(z, 0, None)


def cw_hw(d: float, f_ne: float, f_e: float):
    sec = {k: (v[0] * (f_ne if k == 45 else f_e if k == 90 else 1.0), v[1]) for k, v in SECTOR_MOIST.items()}
    a = (d // 45) * 45 % 360
    b = (a + 45) % 360
    f = (d - (d // 45) * 45) / 45
    return sec[int(a)][0] + (sec[int(b)][0] - sec[int(a)][0]) * f, sec[int(a)][1] + (sec[int(b)][1] - sec[int(a)][1]) * f


def smith_barstad(z, dx, dy, wdir, Cw, Hw, tau_f, pad=60):
    """Igual que build_orografia_pirineo.smith_barstad, con τc y τf separados (allí ambos = 1000 s)."""
    h = np.pad(np.clip(z - 300.0, 0, None), pad, mode="linear_ramp", end_values=0)
    ny, nx = h.shape
    K, L = np.meshgrid(2 * np.pi * np.fft.fftfreq(nx, dx), 2 * np.pi * np.fft.fftfreq(ny, dy))
    th = math.radians(wdir)
    u, v = -U_REF * math.sin(th), -U_REF * math.cos(th)
    sig = u * K + v * L
    s2 = np.where(sig == 0, 1e-18, sig ** 2)
    m2 = (NM ** 2 - s2) / s2 * (K ** 2 + L ** 2)
    m = np.where(m2 >= 0, np.sign(sig) * np.sqrt(np.abs(m2)), 1j * np.sqrt(np.abs(m2)))
    P = Cw * 1j * sig * np.fft.fft2(h) / ((1 - 1j * m * Hw) * (1 + 1j * sig * TAU_C) * (1 + 1j * sig * tau_f))
    return np.clip(np.real(np.fft.ifft2(P))[pad:-pad, pad:-pad] * 3600, 0, None)


def bilinear(lats, lons, f, lat, lon):
    i = int(np.clip(np.searchsorted(lats, lat) - 1, 0, len(lats) - 2))
    j = int(np.clip(np.searchsorted(lons, lon) - 1, 0, len(lons) - 2))
    ty = (lat - lats[i]) / (lats[i + 1] - lats[i])
    tx = (lon - lons[j]) / (lons[j + 1] - lons[j])
    return float((1 - ty) * (1 - tx) * f[i, j] + (1 - ty) * tx * f[i, j + 1] + ty * (1 - tx) * f[i + 1, j] + ty * tx * f[i + 1, j + 1])


def eficiencia_rr(rr: dict[str, float], flujo: dict) -> dict | None:
    """Precipitación media por día de cada rumbo / media de la estación (noviembre–abril). Sin días: None."""
    dias = {s: 0 for s in efi.SECTORES}
    mm = {s: 0.0 for s in efi.SECTORES}
    for d, (w, _) in flujo.items():
        if int(d[5:7]) not in efi.MESES or d not in rr:
            continue
        s = efi.sector(w)
        dias[s] += 1
        mm[s] += rr[d]
    n, tot = sum(dias.values()), sum(mm.values())
    if n < 500 or tot <= 0:
        return None
    media = tot / n
    return {s: (round(mm[s] / dias[s] / media, 2) if dias[s] >= 20 else None) for s in efi.SECTORES}


def lee_mf(mf_dir: str) -> dict[str, dict[str, float]]:
    out = {k: {} for k in MF_CONTROL}
    for dep in ("66", "09"):
        for f in sorted(glob.glob(str(Path(mf_dir) / f"Q_{dep}*.csv.gz"))):
            for r in csv.DictReader(io.StringIO(gzip.decompress(Path(f).read_bytes()).decode("utf-8")), delimiter=";"):
                k = r["NUM_POSTE"].strip()
                if k in out and r["RR"].strip() and r["AAAAMMJJ"] >= "20091101":
                    d = r["AAAAMMJJ"]
                    out[k][f"{d[:4]}-{d[4:6]}-{d[6:]}"] = float(r["RR"])
    return out


def rho(rel: dict, p16: list[float]) -> float | None:
    sec = [s for s in efi.SECTORES if rel.get(s) is not None]
    mod = [sum(p16[i] for i in efi.GRUPO[s]) / len(efi.GRUPO[s]) for s in sec]
    return efi.spearman(mod, [rel[s] for s in sec])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dem-dir", required=True)
    ap.add_argument("--mf-dir", required=True)
    ap.add_argument("--sondeos", help="caché JSON {'AAAA-MM-DDTHH': [dir, m/s]}; si falta, se descarga IGRA2 de Barcelona")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()

    oro = json.loads((ROOT / "src" / "pirineo_orografia.json").read_text(encoding="utf-8"))["puntos"]
    emp = json.loads((ROOT / "src" / "pirineo_saber_local.json").read_text(encoding="utf-8"))["empirico"]["estaciones"]
    sondeos = ({k: tuple(v) for k, v in json.loads(Path(a.sondeos).read_text()).items()} if a.sondeos
               else efi.descarga_sondeos("2009-10-31"))
    flujo = efi.flujo_diario(sondeos)
    mf_rr = lee_mf(a.mf_dir)
    mf_rel = {k: eficiencia_rr(v, flujo) for k, v in mf_rr.items()}
    mf_rel = {k: v for k, v in mf_rel.items() if v}

    lats, lons, z = dem_grid(a.dem_dir)
    dx = DOMAIN["step"] * 111320 * math.cos(math.radians(42.5))
    dy = DOMAIN["step"] * 111320
    puntos = {e["punto"] for e in efi.ESTACIONES.values()} | {p for _, p in MF_CONTROL.values()}
    # Campo con Cw = 1 por dirección y τf: P es lineal en Cw (el recorte a ≥0 es punto a punto).
    base = {}
    for d in DIRS:
        taus = REJILLA["tau_f"] if d in NIEVE_FRIA else (TAU_BASE,)
        for tf in taus:
            _, hw = cw_hw(d, 1.0, 1.0)
            f = smith_barstad(z, dx, dy, d, 1.0, hw, tf)
            base[(d, tf)] = {p: bilinear(lats, lons, f, oro[p]["lat"], oro[p]["lon"]) for p in puntos}

    def p16(punto, f_ne, f_e, tau_f):
        return [round(cw_hw(d, f_ne, f_e)[0] * base[(d, tau_f if d in NIEVE_FRIA else TAU_BASE)][punto], 2) for d in DIRS]

    reproduccion = {k: {"max_dif_mmh": round(max(abs(x - y) for x, y in zip(p16(e["punto"], 1, 1, TAU_BASE),
                                                                                oro[e["punto"]]["p_oro_mmh"])), 2)}
                    for k, e in efi.ESTACIONES.items()}

    combos = list(itertools.product(REJILLA["f_ne"], REJILLA["f_e"], REJILLA["tau_f"]))
    tabla = {}
    for c in combos:
        tabla[c] = {"xema": {k: rho(emp[k]["relativa"], p16(e["punto"], *c)) for k, e in efi.ESTACIONES.items()},
                    "mf": {k: rho(mf_rel[k], p16(MF_CONTROL[k][1], *c)) for k in mf_rel}}
    actual = (1.0, 1.0, TAU_BASE)

    def media(vals):
        v = [x for x in vals if x is not None]
        return round(sum(v) / len(v), 3) if v else None

    def cambio(c):
        return abs(math.log(c[0])) + abs(math.log(c[1])) + abs(math.log(c[2] / TAU_BASE))

    def mejor(est, cota=None):
        cand = [c for c in combos if cota is None or c[2] <= cota]
        return max(cand, key=lambda c: (media([tabla[c]["xema"][k] for k in est]), -cambio(c)))

    def bloque(c):
        return {"f_ne": c[0], "f_e": c[1], "tau_f": c[2], "xema": tabla[c]["xema"], "mf": tabla[c]["mf"],
                "media_xema": media(tabla[c]["xema"].values()), "media_mf": media(tabla[c]["mf"].values()),
                "mf_mejoran": sum(1 for k in tabla[c]["mf"] if tabla[c]["mf"][k] is not None and tabla[actual]["mf"][k] is not None
                                  and tabla[c]["mf"][k] > tabla[actual]["mf"][k] + 0.05),
                "mf_empeoran": sum(1 for k in tabla[c]["mf"] if tabla[c]["mf"][k] is not None and tabla[actual]["mf"][k] is not None
                                   and tabla[c]["mf"][k] < tabla[actual]["mf"][k] - 0.05),
                "discrepancias_xema": {k: efi.contraste(emp[k]["relativa"], p16(e["punto"], *c))["discrepancias"]
                                       for k, e in efi.ESTACIONES.items()}}

    xema = list(efi.ESTACIONES)
    loso = {}
    for fuera in xema:
        resto = [k for k in xema if k != fuera]
        c = mejor(resto, TAU_F_MAX_FISICO)
        loso[fuera] = {"elegido_con_las_otras": {"f_ne": c[0], "f_e": c[1], "tau_f": c[2]},
                       "rho_fuera_actual": tabla[actual]["xema"][fuera], "rho_fuera_elegido": tabla[c]["xema"][fuera]}
    c_all = mejor(xema)
    c_fis = mejor(xema, TAU_F_MAX_FISICO)
    tope = media(tabla[c_all]["xema"].values())
    meseta = sorted([c for c in combos if media(tabla[c]["xema"].values()) >= tope - 0.02], key=cambio)
    res = {
        "estado": "EXPERIMENTAL", "no_aplicado": "src/pirineo_orografia.json no se modifica",
        "generado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "dem": "Copernicus GLO-90 (AWS Open Data), bilineal a 0,01°",
        "sha256_datos": hashlib.sha256(json.dumps([sondeos, mf_rr], sort_keys=True).encode()).hexdigest()[:16],
        "rejilla": {k: list(v) for k, v in REJILLA.items()}, "tau_f_en": list(NIEVE_FRIA),
        "reproduccion_modelo_actual": reproduccion,
        "actual": bloque(actual),
        "optimo_sin_cota": bloque(c_all),
        "elegido_cota_fisica": {**bloque(c_fis), "tau_f_max": TAU_F_MAX_FISICO},
        "meseta_0_02": {"n_combinaciones": len(meseta), "de": len(combos),
                        "nota": "combinaciones a ≤0,02 de la mejor media XEMA; la más cercana a la actual es la candidata prudente",
                        "candidata_prudente": bloque(meseta[0])},
        "loso": loso, "loso_cota_tau_f": TAU_F_MAX_FISICO,
        "loso_media_actual": media(v["rho_fuera_actual"] for v in loso.values()),
        "loso_media_elegido": media(v["rho_fuera_elegido"] for v in loso.values()),
        "solo_un_factor": {
            nombre: {"media_xema": media(tabla[c]["xema"].values()), "media_mf": media(tabla[c]["mf"].values())}
            for nombre, c in (("ne_0,5", (0.5, 1.0, TAU_BASE)), ("e_0,5", (1.0, 0.5, TAU_BASE)),
                              ("tau_f_2000", (1.0, 1.0, 2000.0)), ("ne_e_0,5", (0.5, 0.5, TAU_BASE)))},
        "control_mf": {k: {"nombre": MF_CONTROL[k][0], "punto": MF_CONTROL[k][1], "relativa": v} for k, v in mf_rel.items()},
        "limites": ["4 estaciones de ajuste: muestra pequeña",
                    "Spearman mide el orden de los rumbos, no la cantidad de nieve ni de precipitación",
                    "el rumbo es el del sondeo de Barcelona (150–250 km)",
                    "la precipitación Météo-France incluye la frontal, no solo la orográfica",
                    "U = 14 m/s y Nm fijos: sin T500 ni Froude variable"],
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("reproduccion_modelo_actual", "elegido_cota_fisica", "meseta_0_02", "loso",
                                           "loso_media_actual", "loso_media_elegido", "solo_un_factor")},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
