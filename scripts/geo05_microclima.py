#!/usr/bin/env python3
"""GEO-05 E3: bulbo húmedo horario por cañón georreferenciado, multimodelo, con sensibilidad a viento y a
correcciones microclimáticas experimentales. Salida para el laboratorio v0.7 (sombra).

    python scripts/geo05_microclima.py --osm-dir docs/datos/innivacion/osm --out lab/v07/datos/innivacion.json

Cadena (cada eslabón declara su incertidumbre):
1. **Activos**: solo cañones OSM con relieve (`*-canones-relieve.csv`). Una estación sin cañones en OSM no
   recibe activos: se muestra como zona UNKNOWN. No se fabrica infraestructura.
2. **Perfil del modelo**: Open-Meteo con `elevation=nan` (sin reducción a cota con gradiente fijo) devuelve
   T y Td a 2 m sobre la superficie del modelo y T, HR y altura geopotencial en 850/800/750/700 hPa. Cada
   activo toma T y Td interpolando en altura dentro de ese perfil, de modo que una inversión que el
   modelo resuelva se conserva. Por debajo de la superficie del modelo se usa el valor de 2 m y se marca.
3. **Tw**: ecuación psicrométrica a la presión estándar de la cota (`weather_core.wet_bulb_psychro`).
4. **Microclima (sensibilidad, no calibrado)**: de noche (sol bajo el horizonte), un activo en hondonada
   (TPI < 0) se enfría ΔT = a·(−TPI/100 m)·f(viento) con a ∈ {0, 1, 2} °C y f = 1 si viento < 3 m/s,
   0,5 si < 6 m/s y 0 si es mayor. Td se limita a T.
5. **Viento en el activo**: viento del modelo × clamp(1 − 0,03·Sx, 0,5, 1,5), con Sx de Winstral del sector
   de procedencia más próximo (N, NW, W, S). Sin sector a menos de 45°: factor 1 y marca `sx_UNKNOWN`.
6. **Clases de Tw** (propuesta, sin calibrar): ≤ −6 óptima · −6..−4 eficiente · −4..−2 limitada ·
   −2..−1 marginal · > −1 desfavorable. Son favorabilidad meteorológica, no rendimiento de máquina.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from weather_core import pressure_hpa_at, wet_bulb_psychro  # noqa: E402

MODELOS = ["meteofrance_seamless", "icon_seamless", "ecmwf_ifs025", "gfs_seamless"]
NIVELES = [850, 800, 750, 700]
HORAS = 96
CLASES = [(-6.0, "optima"), (-4.0, "eficiente"), (-2.0, "limitada"), (-1.0, "marginal"), (math.inf, "desfavorable")]
MICRO_A = {"neutro": 0.0, "moderado": 1.0, "fuerte": 2.0}
SECTORES = {"N": 0.0, "NW": 315.0, "W": 270.0, "S": 180.0}
CELDA = 0.04  # grados: agrupa activos que comparten perfil del modelo


def clase_tw(tw):
    if tw is None:
        return "UNKNOWN"
    for lim, nombre in CLASES:
        if tw <= lim:
            return nombre
    return "desfavorable"


def td_desde_hr(t, hr):
    if t is None or hr is None or hr <= 0:
        return None
    g = math.log(hr / 100.0) + 17.62 * t / (243.12 + t)
    return 243.12 * g / (17.62 - g)


def perfil(z_sup, t2, td2, niveles):
    """Lista ordenada [(z, T, Td)] con la superficie y los niveles por encima de ella."""
    pts = [(z_sup + 2.0, t2, td2)] if None not in (z_sup, t2, td2) else []
    for z, t, hr in niveles:
        td = td_desde_hr(t, hr)
        if None not in (z, t, td) and (not pts or z > pts[0][0]):
            pts.append((z, t, td))
    return sorted(pts)


def en_cota(pts, z):
    """(T, Td, marca) interpolados a la cota z dentro del perfil; nunca extrapola hacia arriba."""
    if not pts:
        return None, None, "sin_perfil"
    if z <= pts[0][0]:
        return pts[0][1], pts[0][2], ("bajo_superficie_modelo" if z < pts[0][0] - 2.0 else "")
    for (za, ta, da), (zb, tb, db) in zip(pts, pts[1:]):
        if za <= z <= zb:
            w = (z - za) / (zb - za) if zb > za else 0.0
            return ta + w * (tb - ta), da + w * (db - da), ""
    return None, None, "sobre_perfil"


def factor_viento(sx_por_sector, desde_deg):
    if desde_deg is None:
        return 1.0, "sx_UNKNOWN"
    mejor = min(SECTORES, key=lambda s: abs((desde_deg - SECTORES[s] + 180) % 360 - 180))
    if abs((desde_deg - SECTORES[mejor] + 180) % 360 - 180) > 45 or sx_por_sector.get(mejor) is None:
        return 1.0, "sx_UNKNOWN"
    return max(0.5, min(1.5, 1.0 - 0.03 * sx_por_sector[mejor])), ""


def enfriamiento_micro(a, tpi, viento_ms, noche):
    if not noche or tpi is None or tpi >= 0 or viento_ms is None:
        return 0.0
    f = 1.0 if viento_ms < 3 else (0.5 if viento_ms < 6 else 0.0)
    return a * (-tpi / 100.0) * f


def sol_bajo(lat, lon, iso):
    """Sol bajo el horizonte (elevación < 0) para la hora UTC dada."""
    dt = datetime.fromisoformat(iso)
    n = dt.timetuple().tm_yday
    dec = math.radians(23.45 * math.sin(math.radians(360.0 * (284 + n) / 365.0)))
    hs = dt.hour + dt.minute / 60 + lon / 15.0
    h = math.radians(15.0 * (hs - 12.0))
    la = math.radians(lat)
    return math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(h) < 0


def ventanas(clases_horarias, tiempos, aceptables=("optima", "eficiente", "limitada"), minimo=4):
    """Rachas de horas consecutivas en clases aceptables con duración ≥ minimo h."""
    out, ini = [], None
    for i, c in enumerate(list(clases_horarias) + ["fin"]):
        if c in aceptables and ini is None:
            ini = i
        elif c not in aceptables and ini is not None:
            if i - ini >= minimo:
                out.append({"desde": tiempos[ini], "horas": i - ini})
            ini = None
    return out


# ----------------------------------------------------------------------------- datos

def leer_activos(osm_dir):
    activos = []
    for f in sorted(Path(osm_dir).glob("*-canones-relieve.csv")):
        for r in csv.DictReader(f.open(encoding="utf-8")):
            def num(k):
                v = r.get(k, "UNKNOWN")
                return None if v in ("", "UNKNOWN") else float(v)
            activos.append({"id": r["osm_id"], "estacion": r["estacion"], "lon": float(r["lon"]), "lat": float(r["lat"]),
                            "z": num("dem_z"), "pendiente": num("dem_pendiente"), "orientacion": num("dem_orientacion"),
                            "tpi": num("dem_tpi_1000m"), "sx": {s: num(f"sx_{s}") for s in SECTORES},
                            "rad21dic": num("rad_pot_21dic_MJm2"), "pista_estado": r.get("pista_estado", ""),
                            "modelo_maquina": r.get("modelo_osm") or "UNKNOWN"})
    return activos


def celdas(activos):
    g = {}
    for a in activos:
        k = (round(a["lat"] / CELDA) * CELDA, round(a["lon"] / CELDA) * CELDA)
        g.setdefault(k, []).append(a)
    return g


def fetch_perfiles(coords, modelo, opener=urllib.request.urlopen, horas=HORAS):
    hourly = ["temperature_2m", "dew_point_2m", "wind_speed_10m", "wind_direction_10m", "precipitation"] + \
        [f"{v}_{p}hPa" for p in NIVELES for v in ("temperature", "relative_humidity", "geopotential_height")]
    q = {"latitude": ",".join(f"{la:.3f}" for la, _ in coords), "longitude": ",".join(f"{lo:.3f}" for _, lo in coords),
         "elevation": ",".join("nan" for _ in coords), "hourly": ",".join(hourly), "models": modelo,
         "forecast_hours": horas, "wind_speed_unit": "ms", "timezone": "GMT"}
    url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q)
    for intento in range(4):
        try:
            with opener(url, timeout=60) as r:
                d = json.loads(r.read())
            return d if isinstance(d, list) else [d]
        except Exception:  # noqa: BLE001 - red: se reintenta y, si falla, el modelo queda UNKNOWN
            time.sleep(5 * (intento + 1))
    return None


def series_activo(a, loc, escenario_a):
    h = loc["hourly"]
    zs = loc.get("elevation")
    out = []
    for i, iso in enumerate(h["time"]):
        niv = [(h.get(f"geopotential_height_{p}hPa", [None])[i], h.get(f"temperature_{p}hPa", [None])[i],
                h.get(f"relative_humidity_{p}hPa", [None])[i]) for p in NIVELES]
        pts = perfil(zs, h["temperature_2m"][i], h["dew_point_2m"][i], niv)
        t, td, marca = en_cota(pts, a["z"]) if a["z"] is not None else (None, None, "sin_cota")
        v = h["wind_speed_10m"][i]
        fv, mv = factor_viento(a["sx"], h["wind_direction_10m"][i])
        v_act = v * fv if v is not None else None
        if t is not None:
            t -= enfriamiento_micro(escenario_a, a["tpi"], v_act, sol_bajo(a["lat"], a["lon"], iso))
            td = min(td, t)
        tw = wet_bulb_psychro(t, td, pressure_hpa_at(a["z"])) if t is not None else None
        out.append((tw, v_act, "+".join(x for x in (marca, mv) if x), t, h.get("precipitation", [None] * len(h["time"]))[i]))
    return h["time"], out


def construir(activos, por_modelo, resumen_osm, cobertura, emitido):
    tiempos = None
    salida = []
    for a in activos:
        tw_mod = {}  # modelo -> escenario -> [tw]
        t_mod, p_mod = {}, {}
        viento = []
        marcas = {}
        for m, locs in por_modelo.items():
            if locs is None:
                continue
            loc = locs[a["_celda"]]
            tw_mod[m] = {}
            for esc, aa in MICRO_A.items():
                tt, s = series_activo(a, loc, aa)
                tiempos = tiempos or tt
                tw_mod[m][esc] = [x[0] for x in s]
                if esc == "neutro":
                    t_mod[m] = [x[3] for x in s]
                    p_mod[m] = [x[4] for x in s]
                    if not viento or m == MODELOS[0]:
                        viento = [x[1] for x in s]
                if esc == "neutro":
                    for x in s:
                        if x[2]:
                            clave = f"{m}:{x[2]}"
                            marcas[clave] = marcas.get(clave, 0) + 1
        n = len(tiempos or [])
        central, bajo, alto = [], [], []
        for i in range(n):
            neutros = sorted(v["neutro"][i] for v in tw_mod.values() if v["neutro"][i] is not None)
            todos = [v[e][i] for v in tw_mod.values() for e in MICRO_A if v[e][i] is not None]
            k = len(neutros)
            med = (neutros[k // 2] if k % 2 else (neutros[k // 2 - 1] + neutros[k // 2]) / 2) if neutros else None
            central.append(round(med, 1) if med is not None else None)  # mediana verdadera (VI-D2)
            bajo.append(round(min(todos), 1) if todos else None)
            alto.append(round(max(todos), 1) if todos else None)
        def mediana(series, i):
            v = sorted(x[i] for x in series.values() if x[i] is not None)
            if not v:
                return None
            k = len(v)
            return round(v[k // 2] if k % 2 else (v[k // 2 - 1] + v[k // 2]) / 2, 1)
        t_central = [mediana(t_mod, i) for i in range(n)]
        p_central = [mediana(p_mod, i) for i in range(n)]
        clases = [clase_tw(x) for x in central]
        salida.append({**{k: a[k] for k in ("id", "estacion", "lon", "lat", "z", "pendiente", "orientacion", "tpi",
                                            "rad21dic", "pista_estado", "modelo_maquina")},
                       "sx": a["sx"], "modelos_ok": sorted(tw_mod), "marcas_horas": marcas,
                       "tw_central": central, "tw_min": bajo, "tw_max": alto, "t_central": t_central,
                       "precip_mm": p_central,
                       "viento_ms": [round(v, 1) if v is not None else None for v in viento],
                       "ventanas": ventanas(clases, tiempos or [])})
    return {
        "emitido_utc": emitido, "clase": "EXPERIMENTAL (sombra)", "tiempos": tiempos or [],
        "modelos": {m: ("OK" if por_modelo.get(m) is not None else "UNKNOWN") for m in MODELOS},
        "clases_tw": [{"hasta": (None if math.isinf(lim) else lim), "clase": c} for lim, c in CLASES],
        "escenarios_microclima": MICRO_A,
        "advertencias": [
            "Umbrales de Tw propuestos, sin calibrar: favorabilidad meteorológica, no rendimiento de máquina",
            "Tw central = mediana de modelos sin corrección microclimática; banda = mín/máx de modelos × escenarios",
            "Corrección microclimática y factor de viento heurísticos, sin calibrar",
            "Solo cañones cartografiados en OSM (clase C); ausencia en OSM no es ausencia de infraestructura",
            "Modelo de máquina UNKNOWN salvo que OSM lo declare"],
        "activos": salida,
        "estaciones": resumen_osm,
        "cobertura_oficial": cobertura,
    }


def main(argv=None):  # pragma: no cover - red
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--osm-dir", default=str(ROOT / "docs/datos/innivacion/osm"))
    ap.add_argument("--out", default=str(ROOT / "lab/v07/datos/innivacion.json"))
    a = ap.parse_args(argv)
    activos = leer_activos(a.osm_dir)
    grupos = celdas(activos)
    claves = sorted(grupos)
    for i, k in enumerate(claves):
        for x in grupos[k]:
            x["_celda"] = i
    coords = [(sum(x["lat"] for x in grupos[k]) / len(grupos[k]), sum(x["lon"] for x in grupos[k]) / len(grupos[k]))
              for k in claves]
    por_modelo = {m: fetch_perfiles(coords, m) for m in MODELOS}
    res = json.loads((Path(a.osm_dir) / "resumen.json").read_text(encoding="utf-8"))["estaciones"]
    cob = list(csv.DictReader((Path(a.osm_dir).parent / "cobertura-oficial.csv").open(encoding="utf-8")))
    # geometría ligera: límites y pistas por estación (redondeo a 5 decimales ≈ 1 m)
    geo = {}
    for f in sorted(Path(a.osm_dir).glob("*.geojson")):
        gj = json.loads(f.read_text(encoding="utf-8"))
        geo[f.stem] = [{"capa": ft["properties"]["capa"],
                        "c": [[round(x, 5), round(y, 5)] for x, y in
                              (ft["geometry"]["coordinates"][0] if ft["geometry"]["type"] == "Polygon"
                               else ft["geometry"]["coordinates"])]}
                       for ft in gj["features"] if ft["properties"]["capa"] in ("limite", "pista")]
    out = construir(activos, por_modelo, res, cob, datetime.now(timezone.utc).isoformat(timespec="minutes"))
    out["geometria"] = geo
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(a.out, len(activos), "activos", len(coords), "celdas", out["modelos"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
