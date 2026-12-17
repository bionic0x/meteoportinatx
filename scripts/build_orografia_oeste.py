#!/usr/bin/env python3
"""Fichas de relieve del Pirineo central (Aran, Ribagorza, Alta Ribagorça y Pallars) sin tocar el dominio oriental.

`src/pirineo_orografia.json` cubre 42,15–43,05 N × 1,15–2,65 E. Las seis áreas de esquí del oeste (Baqueira, Cerler,
Boí Taüll, Espot, Port Ainé y Tavascan) quedan fuera o en su borde. Este script calcula, con el MISMO método y los
MISMOS parámetros que `build_orografia_pirineo.py` (Smith y Barstad con la recalibración de diciembre de 2026, ascenso,
CPI y TPI), un dominio occidental aparte, y escribe solo las fichas nuevas. Ningún valor oriental cambia.

DEM: Copernicus GLO-90 (AWS Open Data, `scripts/fetch_dem_pirineo.py`) muestreado bilinealmente en la malla de 0,01°.
La tabla oriental usó GLO-90 a través de la API de elevación de Open-Meteo. Por eso `--control` recalcula el dominio
oriental con este muestreo y compara los valores publicados de sus puntos: la equivalencia es una medida, no un supuesto.

Uso (fuera de CI; numpy, scipy y rasterio; teselas en $SEPI_DATA/terrain/copernicus-glo90):
  SEPI_DATA=... python3 scripts/build_orografia_oeste.py --control          # solo mide; no escribe
  SEPI_DATA=... python3 scripts/build_orografia_oeste.py --out FICHERO.json # fichas del oeste (JSON aparte)
Todo es HIPÓTESIS sin calibrar con observaciones del oeste.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.merge import merge
from scipy.ndimage import gaussian_filter, generic_filter, uniform_filter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import build_abrigo_extra as AB  # noqa: E402
import build_orografia_pirineo as B  # noqa: E402
import build_relieve_residual as R  # noqa: E402
import geo_terrain_core as gt  # noqa: E402
import pirineo  # noqa: E402

# Oeste: el dominio oriental entero más ~1° (≥90 km) a barlovento de Cerler (0,54 E), para que el borde no recorte el
# relieve a barlovento de ninguna de las seis áreas. Mismas latitudes que la tabla oriental.
DOMAIN_OESTE = {"lat_s": 42.15, "lat_n": 43.05, "lon_w": -0.60, "lon_e": 2.65, "step": 0.01}
# Áreas de esquí del oeste: (área, nombre, punto de POIS, vertiente, zona, base, techo, fuente). El punto es el de
# pirineo.POIS (infonieve.es); base y techo, las cotas inferior y superior de snow-forecast (consultado el 16-12-2026).
ESTACIONES_OESTE = [
    ("est_baqueira", "Baqueira Beret", "baqueira", "norte", "Aran", 1538, 2609, "snow-forecast (cotas) / infonieve.es (punto)"),
    ("est_cerler", "Cerler", "cerler", "sur", "Ribagorza", 1504, 2636, "snow-forecast (cotas) / infonieve.es (punto)"),
    ("est_boi_taull", "Boí Taüll", "boi_taull", "sur", "Alta Ribagorça", 2025, 2749,
     "snow-forecast (cotas) / infonieve.es y tiempo.com (punto)"),
    ("est_espot", "Espot", "espot", "sur", "Pallars Sobirà", 1501, 2431, "snow-forecast (cotas) / infonieve.es (punto)"),
    ("est_port_aine", "Port Ainé", "port_aine", "sur", "Pallars Sobirà", 1650, 2441,
     "snow-forecast (cotas) / infonieve.es (punto)"),
    ("est_tavascan", "Tavascan", "tavascan", "sur", "Pallars Sobirà", 1749, 2249, "snow-forecast (cotas) / infonieve.es (punto)"),
]
MARCA = {"dominio_relieve": "oeste"}     # los scripts del dominio oriental no recalculan ni borran estas fichas
# Puntos orientales recalculados en el dominio oeste: contraste de solape.
SOLAPE = None          # None: todos los puntos de la tabla oriental que sean de pirineo.POIS


def grid(dom):
    lats = np.round(np.arange(dom["lat_s"], dom["lat_n"] + 1e-9, dom["step"]), 4)
    lons = np.round(np.arange(dom["lon_w"], dom["lon_e"] + 1e-9, dom["step"]), 4)
    return lats, lons


def dem_glo90(folder: Path, lats, lons):
    """GLO-90 muestreado bilinealmente en los nodos de la malla (EPSG:4326, centro de píxel)."""
    files = sorted(folder.glob("*.tif"))
    if not files:
        raise SystemExit(f"Sin teselas en {folder}")
    srcs = [rasterio.open(f) for f in files]
    try:
        z, tr = merge(srcs)
    finally:
        for s in srcs:
            s.close()
    z = z[0].astype(float)
    LA, LO = np.meshgrid(lats, lons, indexing="ij")
    col = (LO - tr.c) / tr.a - 0.5
    row = (LA - tr.f) / tr.e - 0.5
    c0, r0 = np.floor(col).astype(int), np.floor(row).astype(int)
    fc, fr = col - c0, row - r0
    if c0.min() < 0 or r0.min() < 0 or c0.max() + 1 >= z.shape[1] or r0.max() + 1 >= z.shape[0]:
        raise SystemExit("El dominio se sale de las teselas")
    v = (z[r0, c0] * (1 - fr) * (1 - fc) + z[r0, c0 + 1] * (1 - fr) * fc + z[r0 + 1, c0] * fr * (1 - fc)
         + z[r0 + 1, c0 + 1] * fr * fc)
    return np.clip(v, 0, None)


def campos(lats, lons, z, step):
    """Lo mismo que build_orografia_pirineo.main(): 16 campos de Smith y Barstad, ascenso, CPI y TPI."""
    dx = step * 111320 * math.cos(math.radians(42.5))
    dy = step * 111320
    gy, gx = np.gradient(gaussian_filter(z, 2), dy, dx)
    fields, lift = [], []
    for d in B.DIRS:
        cw, hw = B.moisture(d)
        fields.append(B.smith_barstad(z, dx, dy, d, B.U_REF, cw, hw, tf=B.tau_f(d)))
        th = math.radians(d)
        lift.append(gaussian_filter(-B.U_REF * math.sin(th) * gx - B.U_REF * math.cos(th) * gy, 1.5))
    acc = B.d8_accumulation(z, dx / 1000, dy / 1000)
    p75 = generic_filter(z, lambda w: np.percentile(w, 75), size=(13, 15))
    cpi = np.clip(p75 - z, 0, None) / 100 * np.clip(gaussian_filter(np.log10(acc), 1.0), 0, None)
    tpi = z - uniform_filter(z, size=(7, 9))

    def sample(lat, lon):
        return {"p_oro_mmh": [round(B.bilinear(lats, lons, f, lat, lon), 2) for f in fields],
                "ascenso_ms": [round(B.bilinear(lats, lons, w, lat, lon), 2) for w in lift],
                "cpi": round(B.bilinear(lats, lons, cpi, lat, lon), 2),
                "tpi_m": round(B.bilinear(lats, lons, tpi, lat, lon))}
    return sample


def dem_001_glo30(folder: Path, lats, lons, step):
    """GLO-30 promediado en celdas de 0,01° (como build_relieve_residual.dem_001, con el dominio como argumento)."""
    srcs = [rasterio.open(f) for f in sorted(folder.glob("*.tif"))]
    h = step / 2
    arr, tr = merge(srcs, bounds=(lons[0] - h, lats[0] - h, lons[-1] + h, lats[-1] + h), nodata=R.NODATA)
    for src in srcs:
        src.close()
    z = arr[0].astype("float32")
    z[z <= R.NODATA + 1] = np.nan
    px = round(step / tr.a)
    ny, nx = len(lats), len(lons)
    z = z[: ny * px, : nx * px].reshape(ny, px, nx, px)
    return np.nanmean(z, axis=(1, 3))[::-1].astype(float)


def orografia_modelo(lats, lons):
    """Superficie del ECMWF IFS ENS 0,25° en los nodos del dominio (misma petición que build_relieve_residual)."""
    import urllib.parse
    import urllib.request
    la = np.arange(math.floor(lats[0] / R.PASO_NODO) * R.PASO_NODO, lats[-1] + R.PASO_NODO + 1e-9, R.PASO_NODO)
    lo = np.arange(math.floor(lons[0] / R.PASO_NODO) * R.PASO_NODO, lons[-1] + R.PASO_NODO + 1e-9, R.PASO_NODO)
    nodos = [(round(float(a), 4), round(float(b), 4)) for a in la for b in lo]
    q = {"latitude": ",".join(str(n[0]) for n in nodos), "longitude": ",".join(str(n[1]) for n in nodos),
         "elevation": ",".join("nan" for _ in nodos), "models": "ecmwf_ifs025", "hourly": "temperature_2m",
         "forecast_days": 1, "timezone": "GMT"}
    with urllib.request.urlopen("https://ensemble-api.open-meteo.com/v1/ensemble?" + urllib.parse.urlencode(q),
                                timeout=180) as r:
        data = json.loads(r.read())
    zs = np.array([d["elevation"] for d in data], float).reshape(len(la), len(lo))
    return la, lo, zs, {f"{n[0]},{n[1]}": float(z) for n, z in zip(nodos, zs.ravel())}


def residual(folder30: Path, lats, lons, step):
    """Smith y Barstad sobre GLO-30 promediado menos la orografía del ECMWF, y barrera punto–nodo."""
    z = dem_001_glo30(folder30, lats, lons, step)
    la, lo, zs, nodos = orografia_modelo(lats, lons)
    resid = z - R.interp_malla(la, lo, zs, lats, lons)
    dx = step * 111320 * math.cos(math.radians(42.5))
    dy = step * 111320
    res = []
    for d in B.DIRS:
        cw, hw = B.moisture(d)
        res.append(R.sb_con_signo(resid, dx, dy, d, B.U_REF, cw, hw, tf=B.tau_f(d)))

    def sample(lat, lon):
        out = {"p_oro_residual_mmh": [round(B.bilinear(lats, lons, f, lat, lon), 2) for f in res], "barrera_nodos": {}}
        for nd in R.vecinos(lat, lon):
            k = f"{nd[0]},{nd[1]}"
            if k in nodos:
                b = R.barrera(lats, lons, z, (lat, lon), nd, nodos[k])
                if b is not None:
                    out["barrera_nodos"][k] = round(b)
        return out
    return sample, nodos


def abrigo(folder30: Path, puntos: dict) -> dict:
    """Abrigo por rumbo de procedencia, variante V3 (GLO-30 en UTM 31N a 30 m, 20 km, paso 90 m): build_abrigo_extra."""
    z, tr, crs = AB.mosaico(folder30)
    ids = list(puntos)
    v3, tr30, xs, ys = AB.a_utm(z, tr, crs, [puntos[k][0] for k in ids], [puntos[k][1] for k in ids])
    s = AB.muestreador(v3, tr30)
    out = {}
    for pid, x, y in zip(ids, xs, ys):
        z0 = s(x, y)
        es = [gt.directional_exposure(s, x, y, z0, sec, max_dist=AB.MAX_DIST, step=AB.STEP) if z0 is not None else None
              for sec in AB.SECTORES]
        if all(e is not None for e in es):            # 16 rumbos completos o nada (UNKNOWN, nunca 0)
            out[pid] = {"abrigo_grados": [round(e["angulo_abrigo_grados"], 1) for e in es],
                        "barrera_m": [round(e["barrera_m"]) for e in es]}
    return out


def comparar(pub: dict, new: dict) -> dict:
    """Diferencia entre la ficha publicada y la recalculada: correlación y error en p_oro y ascenso; CPI y TPI."""
    a, b = np.array(pub["p_oro_mmh"]), np.array(new["p_oro_mmh"])
    u, w = np.array(pub["ascenso_ms"]), np.array(new["ascenso_ms"])
    corr = float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else None
    return {"p_oro_corr": None if corr is None else round(corr, 3), "p_oro_mae": round(float(np.abs(a - b).mean()), 3),
            "p_oro_max_pub": round(float(a.max()), 2), "ascenso_mae": round(float(np.abs(u - w).mean()), 3),
            "cpi": [pub["cpi"], new["cpi"]], "tpi_m": [pub["tpi_m"], new["tpi_m"]]}


def aplicar(path: Path):
    """Añade las fichas del oeste. Solo añade o sustituye fichas marcadas como del oeste: el resto no cambia."""
    src = ROOT / "src" / "pirineo_orografia.json"
    doc = json.loads(src.read_text(encoding="utf-8"))
    w = json.loads(path.read_text(encoding="utf-8"))
    for pid, f in w["fichas"].items():
        old = doc["puntos"].get(pid)
        if old is not None and old.get("dominio_relieve") != "oeste":
            raise SystemExit(f"{pid} ya existe en la tabla oriental: no se sobrescribe")
        doc["puntos"][pid] = f
    c = w["control"]
    validos = [v for v in c["p_oro_solape"].values() if v["p_oro_corr"] is not None]
    corr = [v["p_oro_corr"] for v in validos]
    doc["relieve_oeste"] = {
        "dominio": w["dominio_oeste"], "dem": w["dem"], "script": "scripts/build_orografia_oeste.py",
        "puntos": sorted(w["fichas"]), "parametros": R.PARAMETROS,
        "orografia_modelo_nodos_m": w["orografia_modelo_nodos_m"],
        "control": {
            "p_oro_solape": {"n": len(corr), "correlacion_mediana": round(float(np.median(corr)), 3),
                             "correlacion_min": min(corr),
                             "mae_mediana_mmh": round(float(np.median([v["p_oro_mae"] for v in validos])), 3),
                             "nota": "puntos de la tabla oriental recalculados en el dominio oeste; las diferencias "
                                     "mayores (Arcalís, Pal Arinsal, La Massana) son de flujos de WSW a NW, cuyo "
                                     "relieve a barlovento queda fuera de la tabla oriental (1,15° E)"},
            "p_oro_residual_mae_mediana_mmh": round(float(np.median(list(c["p_oro_residual_mae_solape"].values()))), 3),
            "orografia_nodos_max_dif_m": c["orografia_nodos_max_dif_m"], "nodos_comunes": c["nodos_comunes"],
            "abrigo_mae_grados": c["abrigo_mae_grados"]},
        "nota": "mismo método y parámetros que la tabla oriental, en un dominio aparte; HIPÓTESIS sin calibrar con "
                "observaciones del oeste. Los resultados de SEPI no se extienden a estos puntos."}
    src.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{src.relative_to(ROOT)}: {len(w['fichas'])} fichas del oeste")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--control", action="store_true", help="recalcula el dominio oriental y compara; no escribe")
    ap.add_argument("--out", help="JSON de salida con las fichas del oeste y el contraste de solape")
    ap.add_argument("--aplicar", help="incorpora a src/pirineo_orografia.json las fichas de este JSON (salida de --out)")
    a = ap.parse_args()
    if a.aplicar:
        aplicar(Path(a.aplicar))
        return
    raw = os.environ.get("SEPI_DATA")
    if not raw:
        raise SystemExit("Define SEPI_DATA con una carpeta fuera del repositorio.")
    folder = Path(raw).resolve() / "terrain" / "copernicus-glo90"
    pub_doc = json.loads((ROOT / "src" / "pirineo_orografia.json").read_text(encoding="utf-8"))
    pub = pub_doc["puntos"]
    pois = {p[0]: p for p in pirineo.POIS}
    if a.control:
        lats, lons = grid(B.DOMAIN)
        sample = campos(lats, lons, dem_glo90(folder, lats, lons), B.DOMAIN["step"])
        out = {pid: comparar(pub[pid], sample(pois[pid][2], pois[pid][3])) for pid in pois if pid in pub}
        print(json.dumps({"control_dominio_oriental": out}, ensure_ascii=False, indent=1))
        return
    lats, lons = grid(DOMAIN_OESTE)
    sample = campos(lats, lons, dem_glo90(folder, lats, lons), DOMAIN_OESTE["step"])
    folder30 = Path(raw).resolve() / "terrain" / "copernicus-glo30"
    sres, nodos = residual(folder30, lats, lons, DOMAIN_OESTE["step"])
    nuevos = {pid: (pois[pid][2], pois[pid][3]) for _, _, pid, *_ in ESTACIONES_OESTE}
    control_abrigo = ("pal_arinsal", "arcalis", "la_massana", "envalira", "pas_casa")
    ab = abrigo(folder30, {**nuevos, **{k: (pub[k]["lat"], pub[k]["lon"]) for k in control_abrigo}})
    fichas = {}
    for aid, name, pid, vert, zona, base_m, techo_m, fuente in ESTACIONES_OESTE:
        _, pname, la, lo, tipo, pzona, base = pois[pid]
        s = {**sample(la, lo), **sres(la, lo), **ab.get(pid, {})}
        fichas[pid] = {"nombre": pname, "lat": la, "lon": lo, "tipo": tipo, "zona": pzona, "alt_ref": base,
                       "fuente": "pirineo.POIS", **s, "cubeta_calibrable": False, **MARCA}
        fichas[aid] = {"nombre": name, "lat": la, "lon": lo, "tipo": "estacion_esqui", "zona": zona, "vertiente": vert,
                       "base_m": base_m, "techo_m": techo_m, "estado_estacion": None,
                       "fuente": fuente, **s, "cubeta_calibrable": False, **MARCA}
    ids = SOLAPE or [pid for pid in pois if pid in pub]
    solape = {pid: comparar(pub[pid], sample(pois[pid][2], pois[pid][3])) for pid in ids}
    def dif_res(pid):
        a = np.array(pub[pid]["p_oro_residual_mmh"])
        b = np.array(sres(pub[pid]["lat"], pub[pid]["lon"])["p_oro_residual_mmh"])
        return round(float(np.abs(a - b).mean()), 3)
    nodos_comunes = [k for k in nodos if k in pub_doc["relieve_residual"]["orografia_modelo_nodos_m"]]
    control = {
        "p_oro_solape": solape,
        "p_oro_residual_mae_solape": {pid: dif_res(pid) for pid in ids},
        "orografia_nodos_max_dif_m": max((abs(nodos[k] - pub_doc["relieve_residual"]["orografia_modelo_nodos_m"][k])
                                          for k in nodos_comunes), default=None),
        "nodos_comunes": len(nodos_comunes),
        "abrigo_mae_grados": {k: round(float(np.abs(np.array(ab[k]["abrigo_grados"]) - np.array(pub[k]["abrigo_grados"])).mean()), 2)
                              for k in control_abrigo if k in ab and "abrigo_grados" in pub[k]}}
    doc = {"dominio_oeste": DOMAIN_OESTE,
           "dem": "Copernicus GLO-90 (AWS Open Data) muestreado bilinealmente a 0,01°; residual y abrigo con GLO-30",
           "orografia_modelo_nodos_m": {k: v for k, v in nodos.items() if k not in nodos_comunes},
           "fichas": fichas, "control": control}
    text = json.dumps(doc, ensure_ascii=False, indent=1)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(json.dumps({k: v for k, v in control.items() if k != "p_oro_solape"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
