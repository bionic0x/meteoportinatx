"""ALICE-54: rayos (MTG-LI) y nubes frías (MTG-FCI) de Alice a partir del visor público de EUMETSAT.

Lee imágenes en color, no datos nativos: los valores salen de la escala publicada y son aproximados.
Sin `--execute` no usa la red. Investigación experimental: no es un aviso ni una predicción.
"""
import argparse
import datetime as dt
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

VISOR = "https://view.eumetsat.int/geoserver/wms"
CAPAS = {"li": ("mtg_fd:li_afa", 5), "ir": ("mtg_fd:ir105_hrfi", 10)}
OESTE, SUR, ESTE, NORTE = -0.5, 37.6, 3.5, 40.6
ANCHO, ALTO = 400, 300
PORTINATX = (1.52, 39.11)
# Marcas de la leyenda oficial: posición en píxeles y valor. Barra de x=149 a x=635.
MARCAS_RAYOS = ((149, 1.0), (406, 10.0), (635, 20.0))     # destellos que cubren un píxel en 5 min; "20+"
MARCAS_TEMP = ((149, -80.0), (238, -60.0), (369, -30.0), (495, 0.0), (635, 30.0))   # °C; satura en -80
VENTANAS = (("2025-10-11T13:30", "2025-10-11T18:00"), ("2025-10-12T04:00", "2025-10-12T09:30"))


def interpolar(x, marcas):
    """Valor de la escala en la posición x; recorta en los extremos."""
    if x <= marcas[0][0]:
        return marcas[0][1]
    for (x0, v0), (x1, v1) in zip(marcas, marcas[1:]):
        if x <= x1:
            return v0 + (v1 - v0) * (x - x0) / (x1 - x0)
    return marcas[-1][1]


def instantes(paso_min):
    r = []
    for a, b in VENTANAS:
        t, fin = dt.datetime.fromisoformat(a), dt.datetime.fromisoformat(b)
        while t <= fin:
            if t.minute % paso_min == 0:
                r.append(t)
            t += dt.timedelta(minutes=5)
    return r


def nombre(clase, t):
    return f"{clase}_{t:%d%H%M}.png"


def _bajar(params, fichero):
    for k in range(3):
        if fichero.exists():
            return
        try:
            with urllib.request.urlopen(f"{VISOR}?{urllib.parse.urlencode(params)}", timeout=30) as r:
                b = r.read(8_000_000)
            if b[:4] == b"\x89PNG":
                fichero.write_bytes(b)
        except OSError:
            time.sleep(1 + k)


def descargar(destino):
    destino.mkdir(parents=True, exist_ok=True)
    base = {"service": "WMS", "version": "1.3.0", "format": "image/png"}
    for clase, (capa, paso) in CAPAS.items():
        _bajar({**base, "request": "GetLegendGraphic", "width": 640, "height": 80, "layer": capa},
               destino / f"escala_{clase}.png")
        for t in instantes(paso):
            _bajar({**base, "request": "GetMap", "layers": capa, "styles": "", "crs": "EPSG:4326",
                    "bbox": f"{SUR},{OESTE},{NORTE},{ESTE}", "width": ANCHO, "height": ALTO, "transparent": "true",
                    "time": f"{t:%Y-%m-%dT%H:%M}:00.000Z"}, destino / nombre(clase, t))


def analizar(origen):
    """Serie cada 5 min. Una imagen ausente da None, nunca cero."""
    import numpy as np
    from PIL import Image

    abrir = lambda n: np.array(Image.open(origen / n).convert("RGBA")).astype(int)  # noqa: E731
    yy, xx = np.mgrid[:ALTO, :ANCHO]
    dx = (OESTE + (xx + 0.5) * (ESTE - OESTE) / ANCHO - PORTINATX[0]) * 111.2 * np.cos(np.radians(PORTINATX[1]))
    dy = (NORTE - (yy + 0.5) * (NORTE - SUR) / ALTO - PORTINATX[1]) * 111.2
    d = np.hypot(dx, dy)
    km2 = (NORTE - SUR) / ALTO * 111.2 * (ESTE - OESTE) / ANCHO * 111.2 * np.cos(np.radians(PORTINATX[1]))
    esc_li = abrir("escala_li.png")[25, 149:635, :3]
    esc_ir = abrir("escala_ir.png")[25, 150:634, 0]
    grados = np.array([interpolar(150 + int(np.abs(esc_ir - g).argmin()), MARCAS_TEMP) for g in range(256)])
    r = []
    for t in instantes(5):
        o = {"utc": f"{t:%Y-%m-%dT%H:%M}Z", "destellos_max_15km": None, "nucleo_xy_km": None, "nube_min_15km_C": None,
             "nube_mediana_15km_C": None}
        if (origen / nombre("li", t)).exists():
            a = abrir(nombre("li", t))
            n = np.zeros(d.shape)
            con = a[..., 3] > 40
            if con.any():
                col, inv = np.unique(a[con][:, :3], axis=0, return_inverse=True)
                val = [interpolar(149 + int(((esc_li - c) ** 2).sum(1).argmin()), MARCAS_RAYOS) for c in col]
                n[con] = np.array(val)[inv.ravel()]
            o["destellos_max_15km"] = round(float(n[d < 15].max()))
            # Media de todos los píxeles activos: no es el seguimiento de una célula.
            nucleo = (n >= 10) & (d < 60)
            if nucleo.any():
                o["nucleo_xy_km"] = [round(float(dx[nucleo].mean())), round(float(dy[nucleo].mean()))]
        if t.minute % 10 == 0 and (origen / nombre("ir", t)).exists():
            c = grados[abrir(nombre("ir", t))[..., 0]]
            o["nube_min_15km_C"] = round(float(np.percentile(c[d < 15], 5)))
            o["nube_mediana_15km_C"] = round(float(np.median(c[d < 15])))
            o["nube_bajo_m70C_120km_km2"] = round(float((c[d < 120] <= -70).sum() * km2), -2)
            o["nube_bajo_m50C_120km_km2"] = round(float((c[d < 120] <= -50).sum() * km2), -2)
        r.append(o)
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--datos", type=Path, required=True)
    p.add_argument("--execute", action="store_true", help="descarga las imágenes que falten (usa la red)")
    a = p.parse_args()
    if a.execute:
        descargar(a.datos)
    print(json.dumps({"schema": "alice54-tormenta/2", "operational": False,
                      "fuente": "EUMETView (EUMETSAT): LI AFA y FCI IR10.5; valores leídos de la escala de color",
                      "limites": "el color más intenso de los mapas equivale a unos 18 destellos o más; temperatura satura en -80 °C; nubes sin corregir paralaje (10-15 km)",
                      "centro_lon_lat": PORTINATX, "serie": analizar(a.datos)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
