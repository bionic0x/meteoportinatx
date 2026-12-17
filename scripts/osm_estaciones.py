#!/usr/bin/env python3
"""GEO-05: capa geográfica por estación desde OpenStreetMap (clase C), con asociación cañón→pista controlada.

    python scripts/osm_estaciones.py --out-dir salida/            # consulta Overpass (Actions)
    python scripts/osm_estaciones.py --desde overpass.json --out-dir salida/   # reproceso sin red

Una sola consulta Overpass en la caja del Pirineo oriental trae:
- límites de estación (`landuse=winter_sports`, vías y multipolígonos) con su nombre;
- pistas de descenso (`piste:type=downhill`) con geometría y etiquetas de innivación si existen;
- cañones (`man_made=snow_cannon`, nodos y centro de vías).

Por cada estación de ESTACIONES escribe `<slug>.geojson` y `<slug>-canones.csv`, `<slug>-pistas.csv`, más
`resumen.json`. Reglas (no negociables):
- **Pertenencia a estación** solo por punto-en-polígono contra el límite OSM. Un cañón fuera de todo límite
  queda `sin_estacion`; nunca se asigna a la estación más cercana. Si una estación no tiene límite en OSM, su
  estado es `limite_UNKNOWN` y no recibe puntos.
- **Asociación a pista** con dos controles: distancia a la pista más próxima `d1 <= D_MAX` y margen frente a la
  segunda pista distinta `d2 - d1 >= MARGEN`. Si falla el margen: `ambigua` (se guardan ambas candidatas). Si
  `d1 > D_MAX`: `sin_pista`. Umbrales de diseño, **no calibrados**.
- **Cobertura lineal** (pistas etiquetadas con innivación en OSM) va en `<slug>-pistas.csv`, separada del
  inventario de máquinas. No es cobertura oficial: la oficial (clase A) se registra aparte.
- Clase C, ODbL, «© OpenStreetMap contributors». Nada aquí es inventario de ninguna estación.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

BBOX = (42.28, 1.40, 42.72, 2.22)  # sur, oeste, norte, este
D_MAX = 60.0   # m
MARGEN = 25.0  # m

# slug -> (nombre visible, patrón sobre name/name:* del límite OSM; nunca operator)
ESTACIONES = {
    "ax-3-domaines": ("Ax 3 Domaines", r"\bax[ -]+(?:3|trois)[ -]+domaines\b"),
    "masella": ("Masella", r"masella"),
    "la-molina": ("La Molina", r"\bla molina\b"),
    "grandvalira": ("Grandvalira", r"^grandvalira$|grandvalira (pas|grau|soldeu|tarter|canillo|encamp)"),
    "ordino-arcalis": ("Ordino Arcalís", r"arcal[ií]s"),
    "pal-arinsal": ("Pal Arinsal", r"\bpal\b|arinsal"),
    "font-romeu": ("Font-Romeu", r"font[- ]romeu|pyr[ée]n[ée]es 2000"),
    "les-angles": ("Les Angles", r"les angles"),
    "formigueres": ("Formiguères", r"formigu[eè]res"),
    "porte-puymorens": ("Porté-Puymorens", r"port[ée][- ]puymorens"),
}


def query(bbox=BBOX) -> str:
    s, w, n, e = bbox
    b = f"({s},{w},{n},{e})"
    return ("[out:json][timeout:180];("
            f'way["landuse"="winter_sports"]{b};relation["landuse"="winter_sports"]{b};'
            f'way["piste:type"="downhill"]{b};'
            f'node["man_made"="snow_cannon"]{b};way["man_made"="snow_cannon"]{b};'
            ");out tags geom;")


# ----------------------------------------------------------------------------- geometría (sin dependencias)

def _xy(lon, lat, lat0):
    return (lon * math.cos(math.radians(lat0)) * 111320.0, lat * 110540.0)


def dist_punto_linea(p, linea, lat0):
    """Distancia mínima en metros de p=(lon,lat) a una polilínea [(lon,lat),...] (proyección local)."""
    px, py = _xy(*p, lat0)
    best = math.inf
    pts = [_xy(lo, la, lat0) for lo, la in linea]
    if len(pts) == 1:
        return math.hypot(px - pts[0][0], py - pts[0][1])
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        dx, dy = bx - ax, by - ay
        L = dx * dx + dy * dy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
        best = min(best, math.hypot(px - (ax + t * dx), py - (ay + t * dy)))
    return best


def punto_en_anillo(p, anillo):
    x, y = p
    dentro = False
    for (x1, y1), (x2, y2) in zip(anillo, anillo[1:] + anillo[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            dentro = not dentro
    return dentro


def unir_anillos(tramos):
    """Une tramos (listas de (lon,lat)) por extremos coincidentes en anillos cerrados. Tramos sueltos se descartan."""
    tramos = [list(t) for t in tramos if len(t) >= 2]
    anillos = []
    while tramos:
        cur = tramos.pop(0)
        cambiado = True
        while cur[0] != cur[-1] and cambiado:
            cambiado = False
            for i, t in enumerate(tramos):
                if t[0] == cur[-1]:
                    cur += t[1:]
                elif t[-1] == cur[-1]:
                    cur += t[::-1][1:]
                elif t[-1] == cur[0]:
                    cur = t[:-1] + cur
                elif t[0] == cur[0]:
                    cur = t[::-1][:-1] + cur
                else:
                    continue
                tramos.pop(i)
                cambiado = True
                break
        if cur[0] == cur[-1] and len(cur) >= 4:
            anillos.append(cur)
    return anillos


def _geom(el):
    return [(g["lon"], g["lat"]) for g in el.get("geometry") or [] if g]


def _nombre(tags):
    # Solo nombres: `operator` no identifica la estación (Grandvalira Resorts opera también Arcalís y Pal).
    return " ".join(v for k, v in tags.items() if k == "name" or k.startswith("name:")).lower()


# ----------------------------------------------------------------------------- clasificación

def extraer(elements):
    limites, pistas, canones = [], [], []
    for el in elements:
        t = el.get("tags", {})
        if t.get("landuse") == "winter_sports":
            if el["type"] == "way":
                anillos = unir_anillos([_geom(el)])
            else:
                anillos = unir_anillos([_geom(m) for m in el.get("members", []) if m.get("role") in ("outer", "")])
            if anillos:
                limites.append({"osm_id": f"{el['type']}/{el['id']}", "nombre": t.get("name", ""),
                                "texto": _nombre(t), "anillos": anillos})
        elif t.get("piste:type") == "downhill" and el["type"] == "way":
            g = _geom(el)
            if len(g) >= 2:
                pistas.append({"osm_id": f"way/{el['id']}", "nombre": t.get("piste:name") or t.get("name") or "",
                               "dificultad": t.get("piste:difficulty", ""),
                               "innivacion_osm": t.get("piste:snowmaking") or t.get("snowmaking") or "",
                               "geom": g})
        elif t.get("man_made") == "snow_cannon":
            lat = el.get("lat", (el.get("center") or {}).get("lat"))
            lon = el.get("lon", (el.get("center") or {}).get("lon"))
            if lat is None and el.get("geometry"):
                g = _geom(el)
                lon, lat = sum(x for x, _ in g) / len(g), sum(y for _, y in g) / len(g)
            if lat is not None:
                canones.append({"osm_id": f"{el['type']}/{el['id']}", "lon": lon, "lat": lat,
                                "tipo": t.get("snow_cannon", "unknown"),
                                "modelo_osm": t.get("model") or t.get("manufacturer") or ""})
    return limites, pistas, canones


def limites_de(slug, limites):
    pat = re.compile(ESTACIONES[slug][1])
    return [lim for lim in limites if pat.search(lim["texto"])]


def estacion_de(p, por_estacion):
    hits = [s for s, lims in por_estacion.items() if any(punto_en_anillo(p, a) for lim in lims for a in lim["anillos"])]
    if not hits:
        return "sin_estacion", []
    return (hits[0], hits) if len(hits) == 1 else ("ambigua_estacion", hits)


def asociar_pista(p, pistas, d_max=D_MAX, margen=MARGEN):
    lat0 = p[1]
    ds = sorted(((dist_punto_linea(p, pi["geom"], lat0), pi) for pi in pistas), key=lambda x: x[0])
    if not ds or ds[0][0] > d_max:
        return {"estado": "sin_pista", "d1_m": round(ds[0][0], 1) if ds else None, "candidatas": []}
    d1, p1 = ds[0]
    clave1 = p1["nombre"] or p1["osm_id"]
    otra = next(((d, pi) for d, pi in ds[1:] if (pi["nombre"] or pi["osm_id"]) != clave1), None)
    if otra and otra[0] - d1 < margen:
        p2 = otra[1]
        if p1["nombre"] and p2["nombre"]:
            motivo = "dos_pistas_con_nombre"
        else:
            ext1 = {p1["geom"][0], p1["geom"][-1]}
            contiguas = bool(ext1 & {p2["geom"][0], p2["geom"][-1]})
            motivo = "tramo_sin_nombre_contiguo" if contiguas else "tramo_sin_nombre_no_contiguo"
        return {"estado": "ambigua", "motivo": motivo, "d1_m": round(d1, 1), "d2_m": round(otra[0], 1),
                "candidatas": [p1["osm_id"], p2["osm_id"]]}
    return {"estado": "asociada_controlada", "d1_m": round(d1, 1),
            "d2_m": round(otra[0], 1) if otra else None, "candidatas": [p1["osm_id"]]}


def construir(elements, now=None):
    limites, pistas, canones = extraer(elements)
    por_est = {s: limites_de(s, limites) for s in ESTACIONES}
    # pistas: pertenecen a la estación si su punto medio cae dentro del límite
    pistas_est = {s: [] for s in ESTACIONES}
    for pi in pistas:
        mid = pi["geom"][len(pi["geom"]) // 2]
        est, _ = estacion_de(mid, por_est)
        if est in pistas_est:
            pistas_est[est].append(pi)
    out = {s: {"canones": [], "pistas": pistas_est[s]} for s in ESTACIONES}
    fuera = []
    for c in canones:
        p = (c["lon"], c["lat"])
        est, hits = estacion_de(p, por_est)
        if est in out:
            c.update(estacion=est, **{"pista_" + k: v for k, v in asociar_pista(p, pistas_est[est]).items()})
            out[est]["canones"].append(c)
        else:
            c.update(estacion=est, estaciones_candidatas=hits)
            fuera.append(c)
    meta = {"fuente": "OpenStreetMap vía Overpass", "licencia": "ODbL", "atribucion": "© OpenStreetMap contributors",
            "clase_evidencia": "C", "consultado_utc": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
            "bbox": BBOX, "umbrales": {"D_MAX_m": D_MAX, "MARGEN_m": MARGEN, "calibrados": False},
            "advertencia": "Clase C sin validar: no es inventario de ninguna estación; UNKNOWN no es cero."}
    resumen = {"metadata": meta, "estaciones": {}, "fuera_de_limites": len(fuera)}
    for s, d in out.items():
        estados = {}
        for c in d["canones"]:
            k = c["pista_estado"] + (":" + c["pista_motivo"] if c.get("pista_motivo") else "")
            estados[k] = estados.get(k, 0) + 1
        resumen["estaciones"][s] = {
            "nombre": ESTACIONES[s][0],
            "limite": "ok" if por_est[s] else "limite_UNKNOWN",
            "limites_osm": [lim["osm_id"] for lim in por_est[s]],
            "canones_osm": len(d["canones"]), "asociacion": estados,
            "pistas_osm": len(d["pistas"]),
            "pistas_con_innivacion_osm": sum(1 for pi in d["pistas"] if pi["innivacion_osm"] in ("yes", "true")),
        }
    return out, por_est, fuera, resumen


def geojson_estacion(slug, d, lims, meta):
    feats = [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [a for a in lim["anillos"]]},
              "properties": {"capa": "limite", "osm_id": lim["osm_id"], "nombre": lim["nombre"]}} for lim in lims]
    feats += [{"type": "Feature", "geometry": {"type": "LineString", "coordinates": pi["geom"]},
               "properties": {"capa": "pista", "osm_id": pi["osm_id"], "nombre": pi["nombre"],
                              "dificultad": pi["dificultad"], "innivacion_osm": pi["innivacion_osm"] or "UNKNOWN"}}
              for pi in d["pistas"]]
    feats += [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [c["lon"], c["lat"]]},
               "properties": {"capa": "canon", **{k: v for k, v in c.items() if k not in ("lon", "lat")}}}
              for c in d["canones"]]
    return {"type": "FeatureCollection", "features": feats, "metadata": {**meta, "estacion": ESTACIONES[slug][0]}}


CAMPOS_CANON = ["osm_id", "lon", "lat", "tipo", "modelo_osm", "estacion", "pista_estado", "pista_motivo",
                "pista_d1_m", "pista_d2_m",
                "pista_candidatas"]
CAMPOS_PISTA = ["osm_id", "nombre", "dificultad", "innivacion_osm", "longitud_m"]


def longitud(g):
    lat0 = g[0][1]
    pts = [_xy(lo, la, lat0) for lo, la in g]
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def escribir(out_dir, out, por_est, fuera, resumen):
    od = Path(out_dir)
    od.mkdir(parents=True, exist_ok=True)
    meta = resumen["metadata"]
    for s, d in out.items():
        (od / f"{s}.geojson").write_text(json.dumps(geojson_estacion(s, d, por_est[s], meta), ensure_ascii=False),
                                         encoding="utf-8")
        with (od / f"{s}-canones.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, CAMPOS_CANON, extrasaction="ignore")
            w.writeheader()
            for c in d["canones"]:
                w.writerow({**c, "pista_candidatas": ";".join(c.get("pista_candidatas", [])),
                            "pista_d2_m": c.get("pista_d2_m") if c.get("pista_d2_m") is not None else ""})
        with (od / f"{s}-pistas.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, CAMPOS_PISTA)
            w.writeheader()
            for pi in d["pistas"]:
                w.writerow({"osm_id": pi["osm_id"], "nombre": pi["nombre"], "dificultad": pi["dificultad"],
                            "innivacion_osm": pi["innivacion_osm"] or "UNKNOWN",
                            "longitud_m": round(longitud(pi["geom"]))})
    with (od / "fuera-de-limites.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["osm_id", "lon", "lat", "tipo", "estacion", "estaciones_candidatas"], extrasaction="ignore")
        w.writeheader()
        for c in fuera:
            w.writerow({**c, "estaciones_candidatas": ";".join(c.get("estaciones_candidatas", []))})
    (od / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--desde", help="respuesta Overpass ya descargada (JSON)")
    ap.add_argument("--guardar-crudo", help="guarda la respuesta Overpass en esta ruta")
    a = ap.parse_args(argv)
    if a.desde:
        data = json.loads(Path(a.desde).read_text(encoding="utf-8"))
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from osm_snow_cannons import fetch
        data = fetch(query())
        if a.guardar_crudo:
            Path(a.guardar_crudo).write_text(json.dumps(data), encoding="utf-8")
    out, por_est, fuera, resumen = construir(data.get("elements", []))
    escribir(a.out_dir, out, por_est, fuera, resumen)
    print(json.dumps({s: {k: v for k, v in r.items() if k != "limites_osm"} for s, r in resumen["estaciones"].items()},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
