#!/usr/bin/env python3
"""Contraste independiente de la recalibración del relieve con las estaciones del Servei Meteorològic d'Andorra (SMA).

Estas estaciones no intervinieron ni en la hipótesis ni en el ajuste. No se ajusta nada: se evalúan las mismas
configuraciones fijadas en el experimento (scripts/contraste_independiente_relieve.py: CONFIGS), entre ellas la
«actual» de noviembre de 2026 y la «elegida», hoy aplicada al relieve.

Datos: formulario público de climatología del SMA (www.meteo.ad/en/climatology, «Data for a specific period»,
datos diarios). Variables `neu` (la web la rotula «New snow depth (cm)», pero los valores son el espesor total en
metros: 0,23 → 0,49 en Ransol durante Gloria) y `prec_total` (mm). El SMA las publica como datos abiertos y pide
citar la fuente: Servei Meteorològic Nacional d'Andorra. La base de datos está en revisión y validación.

Métrica: Spearman entre la eficiencia por rumbo (sondeo de Barcelona, noviembre–abril) y el forzamiento del
modelo en el punto más cercano (≤3,6 km). Espesor con el mismo método que XEMA; precipitación como Météo-France.

Uso (fuera de CI; numpy, tifffile, imagecodecs):
  python3 scripts/contraste_sma_andorra.py --dem-dir DIR_GLO90 --cache DIR_FUERA_DEL_REPO [--sondeos bcn700.json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import importlib.util
import json
import math
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "datos" / "experimentos" / "contraste-sma-andorra-2026-12.json"
URL = "https://www.meteo.ad/en/climatology/list2"


def _mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def dependencias():
    """Carga diferida: el análisis necesita numpy; leer y parsear el SMA no (tests sin numpy en CI)."""
    ci = _mod("ci", ROOT / "scripts" / "contraste_independiente_relieve.py")
    return ci, ci.exp, ci.efi

# Estación SMA → (nombre, altitud m, punto del modelo a ≤3,6 km, distancia km). Coordenadas de www.meteo.ad/en/stations.
ESTACIONES = {
    "99130006": ("Envalira", 2510, "envalira", 0.9),
    "99130008": ("La Comella", 1225, "andorra_vella", 1.2),
    "99130007": ("Les Salines", 1445, "est_arcalis", 3.3),
    "99130004": ("Ransol - FEDA", 1641, "el_tarter", 1.2),
    "99130002": ("Engolasters - FEDA", 1638, "escaldes", 2.3),
    "99130012": ("Bony de les Neres", 2080, "encamp", 1.7),
    "99130014": ("Sorteny", 2271, "pic_estanyo", 1.8),
    "99130019": ("Tossa Espiolets", 2446, "soldeu", 2.2),
    "99130022": ("Coll Ordino", 1901, "encamp", 2.5),
    "99130020": ("Grau Roig - FEDA", 2090, "grau_roig", 1.8),
    "99130016": ("La Margineda - FEDA", 950, "andorra_vella", 3.4),
    "99130023": ("La Solana", 2470, "pic_cabaneta", 2.2),
    "99130001": ("FEDA (Central)", 1135, "escaldes", 1.4),
}
TEMPORADAS = range(2009, 2026)          # 2009-10 … 2025-26
MIN_DIAS = 300


def descarga(est: str, y: int, cache: Path) -> list[list[str]]:
    f = cache / f"{est}_{y}.json"
    if f.exists():
        return json.loads(f.read_text())
    q = [("estacio", est), ("dia_desde", 1), ("mes_desde", 11), ("any_desde", y), ("mesura", 0),
         ("dades", "neu"), ("dades", "prec_total"), ("dia_hasta", 30), ("mes_hasta", 4), ("any_hasta", y + 1)]
    req = urllib.request.Request(URL + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "MeteoPortinatx/contraste"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        if resp.status != 200:
            raise RuntimeError(f"SMA {est} {y}: HTTP {resp.status}")
        t = resp.read().decode("utf-8", "replace")
    if "<form name='climatologia'" not in t and "<table" not in t:
        raise RuntimeError(f"SMA {est} {y}: respuesta inesperada; no se guarda en caché")
    i = t.find("<table")
    tabla = t[i:t.find("</table>", i)] if i >= 0 else ""
    filas = []
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", tabla, re.S)[1:]:
        filas.append([re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", "", c))).strip()
                      for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)])
    cache.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(filas))               # [] = la página del SMA llegó bien, pero sin tabla para esa temporada
    time.sleep(1.0)
    return filas


def num(s: str):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def series(filas: list[list[str]]) -> tuple[dict[str, float], dict[str, float]]:
    """Columnas: 0 fecha (M/D/AAAA en la versión inglesa), 4 espesor (m), 6 precipitación (mm)."""
    esp, rr = {}, {}
    for c in filas:
        if len(c) < 7:
            continue
        m = re.match(r"(\d+)/(\d+)/(\d{4})", c[0])
        if not m:
            continue
        d = dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat()
        e, p = num(c[4]), num(c[6])
        if e is not None and -0.05 <= e <= 8.0:
            esp[d] = max(0.0, e) * 100.0                     # m → cm
        if p is not None and 0.0 <= p <= 400.0:
            rr[d] = p
    return esp, rr


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dem-dir", required=True)
    ap.add_argument("--cache", required=True, help="carpeta fuera del repositorio para las descargas del SMA")
    ap.add_argument("--sondeos")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    ci, exp, efi = dependencias()
    cache = Path(a.cache)
    oro = json.loads((ROOT / "src" / "pirineo_orografia.json").read_text(encoding="utf-8"))["puntos"]
    sondeos = ({k: tuple(v) for k, v in json.loads(Path(a.sondeos).read_text()).items()} if a.sondeos
               else efi.descarga_sondeos("2009-10-31"))
    flujo = efi.flujo_diario(sondeos)
    datos = {}
    for k in ESTACIONES:
        esp, rr = {}, {}
        for y in TEMPORADAS:
            e, r = series(descarga(k, y, cache))
            esp.update(e)
            rr.update(r)
        datos[k] = (esp, rr)

    lats, lons, z = exp.dem_grid(a.dem_dir)
    dx = exp.DOMAIN["step"] * 111320 * math.cos(math.radians(42.5))
    dy = exp.DOMAIN["step"] * 111320
    puntos = {v[2] for v in ESTACIONES.values()}
    taus = sorted({c[2] for c in ci.CONFIGS.values()} | {exp.TAU_BASE})
    base = {}
    for d in exp.DIRS:
        for tf in (taus if d in exp.NIEVE_FRIA else (exp.TAU_BASE,)):
            _, hw = exp.cw_hw(d, 1.0, 1.0)
            f = exp.smith_barstad(z, dx, dy, d, 1.0, hw, tf)
            base[(d, tf)] = {p: exp.bilinear(lats, lons, f, oro[p]["lat"], oro[p]["lon"]) for p in puntos}

    def p16(punto, f_ne, f_e, tau_f):
        return [round(exp.cw_hw(d, f_ne, f_e)[0] * base[(d, tau_f if d in exp.NIEVE_FRIA else exp.TAU_BASE)][punto], 2)
                for d in exp.DIRS]                      # 0,01 mm/h, como en el experimento

    estaciones, rho_esp, rho_rr = {}, {}, {}
    for k, (nombre, alt, punto, dist) in ESTACIONES.items():
        esp, rr = datos[k]
        fila = {"nombre": nombre, "altitud_m": alt, "punto": punto, "dist_km": dist,
                "dias_espesor": len(esp), "dias_precipitacion": len(rr)}
        ef = efi.eficiencia(esp, flujo) if esp else {"estado": "UNKNOWN"}
        if ef["estado"] == "OK" and sum(ef["dias"].values()) >= MIN_DIAS and ef.get("cm_total", 0) >= 100:
            fila["espesor"] = ef
            rho_esp[k] = {n: exp.rho(ef["relativa"], p16(punto, *c)) for n, c in ci.CONFIGS.items()}
        else:
            fila["espesor"] = {"estado": "UNKNOWN", "motivo": "serie corta o sin aumentos de espesor"}
        er = exp.eficiencia_rr(rr, flujo) if rr else None
        if er:
            fila["precipitacion_relativa"] = er
            rho_rr[k] = {n: exp.rho(er, p16(punto, *c)) for n, c in ci.CONFIGS.items()}
        else:
            fila["precipitacion_relativa"] = "UNKNOWN"
        estaciones[k] = fila

    def media(tabla, n):
        v = [r[n] for r in tabla.values() if r.get(n) is not None]
        return round(sum(v) / len(v), 3) if v else None

    res = {
        "estado": "EXPERIMENTAL", "no_aplicado": "contraste sin ajuste; no modifica src/",
        "generado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "fuente": "Servei Meteorològic Nacional d'Andorra (www.meteo.ad), datos diarios del formulario de climatología",
        "sha256_datos": hashlib.sha256(json.dumps([sondeos, datos], sort_keys=True).encode()).hexdigest()[:16],
        "configuraciones": {n: {"f_ne": c[0], "f_e": c[1], "tau_f": c[2]} for n, c in ci.CONFIGS.items()},
        "rho_espesor": rho_esp, "rho_precipitacion": rho_rr,
        "media_espesor": {n: media(rho_esp, n) for n in ci.CONFIGS},
        "media_precipitacion": {n: media(rho_rr, n) for n in ci.CONFIGS},
        "estaciones": estaciones,
        "limites": ["la variable `neu` se interpreta como espesor total en metros (la web la rotula como nieve nueva en cm)",
                    "el SMA declara su base de datos en revisión y validación",
                    "varias estaciones comparten punto del modelo (encamp, escaldes, andorra_vella)",
                    "las altitudes de estación y punto del modelo difieren hasta ~1000 m en fondos de valle",
                    "el rumbo es el del sondeo de Barcelona"],
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("rho_espesor", "rho_precipitacion", "media_espesor", "media_precipitacion")},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
