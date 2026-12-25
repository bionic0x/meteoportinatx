"""ALICE-31: vegetación en la obra de la UA-06PO con Sentinel-2 (lectura pública, bajo demanda).

Lee solo la ventana de Portinatx de los COG públicos de Sentinel-2 L2A. Requiere numpy y rasterio.
Detecta pérdida de vegetación; NO distingue asfalto de tierra desnuda.
Contiene datos Copernicus Sentinel modificados.
"""
import argparse
import json
import re

BASE = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/31/S/CD/"
VENTANA = (371600, 4329400, 372800, 4330700)      # EPSG:32631, múltiplos de 10 m
OBRA = (372000, 4329740, 372260, 4330260)
NUBE_O_SOMBRA = (0, 1, 3, 8, 9, 10)               # clases SCL excluidas; 0 = sin dato
MAX_EXCLUIDO = 0.12


def url(escena, banda):
    m = re.fullmatch(r"(S2[ABC])_(\d{4})(\d{2})(\d{2})", escena)
    if not m or banda not in ("B04", "B08", "SCL"):
        raise ValueError("escena o banda fuera de contrato")
    sat, a, mes, d = m.groups()
    return f"{BASE}{a}/{int(mes)}/{sat}_31SCD_{a}{mes}{d}_0_L2A/{banda}.tif"


def ndvi(rojo, nir, scl):
    """NDVI con nubes, sombras y huecos como NaN. None si se excluye demasiada ventana."""
    import numpy as np
    fuera = np.isin(scl, NUBE_O_SOMBRA)
    if fuera.mean() > MAX_EXCLUIDO:
        return None
    r, n = rojo.astype(float), nir.astype(float)
    s = r + n
    v = np.full(r.shape, np.nan)
    np.divide(n - r, s, out=v, where=(s > 0) & ~fuera)
    return v


def mascara_perdida(antes, despues, umbral=-0.10, minimo=0.25):
    """Píxeles de la obra que tenían vegetación y la pierden. NaN nunca cuenta como pérdida."""
    import numpy as np
    x0, _, _, y1 = VENTANA
    f, c = np.indices(antes.shape)
    x, y = x0 + 5 + 10 * c, y1 - 5 - 10 * f
    dentro = (x > OBRA[0]) & (x < OBRA[2]) & (y > OBRA[1]) & (y < OBRA[3])
    with np.errstate(invalid="ignore"):
        return dentro & (antes > minimo) & (despues - antes < umbral)


def leer(escena):
    import numpy as np
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.windows import from_bounds
    forma = ((VENTANA[3] - VENTANA[1]) // 10, (VENTANA[2] - VENTANA[0]) // 10)
    b = {}
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="30", GDAL_HTTP_MAX_RETRY="2"):
        for banda in ("B04", "B08", "SCL"):
            with rasterio.open("/vsicurl/" + url(escena, banda)) as ds:
                if ds.crs.to_epsg() != 32631:
                    raise ValueError("CRS inesperado")
                b[banda] = ds.read(1, window=from_bounds(*VENTANA, ds.transform), out_shape=forma,
                                   resampling=Resampling.nearest)
    v = ndvi(b["B04"], b["B08"], b["SCL"])
    return None if v is None else np.asarray(v)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--antes", nargs="+", required=True, help="escenas, p. ej. S2C_20250809")
    p.add_argument("--despues", nargs="+", required=True)
    p.add_argument("--execute", action="store_true", help="sin esto solo muestra las direcciones")
    a = p.parse_args()
    if not a.execute:
        print(json.dumps({"state": "PLAN_ONLY", "urls": [url(e, "B04") for e in a.antes + a.despues]}, indent=2))
        return 0
    import numpy as np
    series, usadas = [], []
    for grupo in (a.antes, a.despues):
        pares = [(e, leer(e)) for e in grupo]
        validas = [(e, v) for e, v in pares if v is not None]
        if not validas:
            print(json.dumps({"state": "UNKNOWN", "motivo": "ninguna escena despejada en un grupo"}))
            return 1
        usadas.append([e for e, _ in validas])
        series.append(np.nanmedian(np.stack([v for _, v in validas]), axis=0))
    m = mascara_perdida(*series)
    print(json.dumps({"schema": "alice31-sentinel2/1", "operational": False, "escenas": usadas,
                      "perdida_ha": round(float(m.sum()) / 100, 2),
                      "sensibilidad_ha": {str(u): round(float(mascara_perdida(*series, umbral=u).sum()) / 100, 2)
                                          for u in (-0.08, -0.10, -0.15)}}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
