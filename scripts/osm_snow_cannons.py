#!/usr/bin/env python3
"""GEO-05: capa preliminar de cañones de nieve desde OpenStreetMap (clase de evidencia C, sin validar).

    python scripts/osm_snow_cannons.py --out cañones.geojson [--bbox 42.25,1.35,42.75,2.25] [--andorra]

Consulta Overpass por `man_made=snow_cannon` (nodos y vías) en Andorra (`--andorra`) o en una caja. Escribe un
GeoJSON con el tipo (`snow_cannon=fan|lance`, si está etiquetado) y un recuento. Reglas:
- **Clase C:** OSM no garantiza completitud ni exactitud, y los cañones móviles no deberían estar mapeados como
  fijos. El recuento **no** es el inventario de ninguna estación y no se compara con cifras oficiales como si lo
  fuera (Grandvalira declara 795 cañones **simultáneos**, que no es lo mismo que el total instalado).
- Licencia **ODbL**: la atribución «© OpenStreetMap contributors» va en el propio fichero.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone

OVERPASS = "https://overpass-api.de/api/interpreter"


def query(andorra: bool, bbox: tuple | None) -> str:
    sel = '["man_made"="snow_cannon"]'
    if andorra:
        return (f'[out:json][timeout:90];area["ISO3166-1"="AD"][admin_level=2]->.a;'
                f'(node{sel}(area.a);way{sel}(area.a););out tags center;')
    s, w, n, e = bbox
    return f'[out:json][timeout:90];(node{sel}({s},{w},{n},{e});way{sel}({s},{w},{n},{e}););out tags center;'


def to_geojson(elements, now=None):
    feats = []
    for el in elements:
        lat = el.get("lat", (el.get("center") or {}).get("lat"))
        lon = el.get("lon", (el.get("center") or {}).get("lon"))
        if lat is None or lon is None:
            continue
        tags = el.get("tags", {})
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                      "properties": {"osm_id": f"{el['type']}/{el['id']}", "tipo": tags.get("snow_cannon", "unknown"),
                                     "clase_evidencia": "C", "validado": False}})
    counts = Counter(f["properties"]["tipo"] for f in feats)
    return {"type": "FeatureCollection", "features": feats,
            "metadata": {"fuente": "OpenStreetMap vía Overpass", "licencia": "ODbL",
                         "atribucion": "© OpenStreetMap contributors",
                         "consultado_utc": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
                         "recuento": len(feats), "por_tipo": dict(counts),
                         "advertencia": "Clase C, sin validar: no es el inventario de ninguna estación."}}


def fetch(q: str, opener=urllib.request.urlopen, sleep=time.sleep) -> dict:
    """POST a Overpass con reintentos ante 429/502/503/504 (esperas 20, 60 y 120 s). Después: excepción."""
    req = urllib.request.Request(OVERPASS, data=urllib.parse.urlencode({"data": q}).encode(),
                                 headers={"User-Agent": "MeteoPortinatx-GEO05/0.1 (+research)"})
    for wait in (0, 20, 60, 120):
        sleep(wait)
        try:
            with opener(req, timeout=120) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 502, 503, 504) or wait == 120:
                raise


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--andorra", action="store_true")
    ap.add_argument("--bbox", default="42.25,1.35,42.75,2.25", help="sur,oeste,norte,este")
    a = ap.parse_args(argv)
    q = query(a.andorra, None if a.andorra else tuple(float(x) for x in a.bbox.split(",")))
    data = fetch(q)
    gj = to_geojson(data.get("elements", []))
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(gj, f, ensure_ascii=False)
    print(json.dumps(gj["metadata"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
