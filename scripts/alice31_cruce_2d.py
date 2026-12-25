"""ALICE-31: sensibilidad 2D del cruce del torrente con la C-733 según su abertura.

Aguas someras con inercia local (Bates et al., 2010), caudal constante y lecho fijo. Requiere numpy.
Compara hipótesis de abertura, porque la real es UNKNOWN. NO reconstruye Alice, no predice inundaciones,
no incluye presión bajo el tablero, arrastres, edificios ni tubos. No es un aviso.
"""
import argparse
import json

import numpy as np

G = 9.81
SECO = 1e-3


def simular(z, dx, caudal, fuente, n=0.05, t_fin=3600.0, abiertos=(), pendiente=0.01, h0=None, parada=None):
    """Devuelve calado final, calado máximo, series y balance de masa.

    z: cotas (filas, columnas). fuente: máscara donde entra `caudal` (m3/s). abiertos: bordes N/S/O/E con salida libre.
    parada: máscara; si se moja, se anota el primer instante (p. ej. la calzada).
    """
    z = np.asarray(z, float)
    if not np.isfinite(z).all():
        raise ValueError("el terreno tiene huecos: UNKNOWN no es cota cero")
    if caudal < 0 or dx <= 0 or n <= 0 or (caudal > 0 and not fuente.any()):
        raise ValueError("parámetros no válidos")
    h = np.zeros_like(z) if h0 is None else np.array(h0, float)
    v0 = h.sum() * dx * dx
    qx, qy = np.zeros((z.shape[0], z.shape[1] + 1)), np.zeros((z.shape[0] + 1, z.shape[1]))
    zx, zy = np.maximum(z[:, 1:], z[:, :-1]), np.maximum(z[1:], z[:-1])
    entra = caudal / (fuente.sum() * dx * dx) if caudal else 0.0
    t = sale = entrado = 0.0
    hmax, serie, mojado, prox = h.copy(), [], None, 0.0

    def cara(q, eta_a, eta_b, zf, dt):
        hf = np.maximum(np.maximum(eta_a, eta_b) - zf, 0)
        hs = np.maximum(hf, SECO)
        qn = (q - G * hs * dt * (eta_b - eta_a) / dx) / (1 + G * dt * n * n * np.abs(q) / hs ** (7 / 3))
        # Tope crítico; si la lámina aguas abajo no ahoga el umbral, el de vertedero en pared gruesa.
        libre = np.minimum(eta_a, eta_b) - zf < 2 / 3 * hf
        tope = hf * np.sqrt(G * hf) * np.where(libre, (2 / 3) ** 1.5, 1.0)
        return np.where(hf > SECO, np.clip(qn, -tope, tope), 0.0)

    while t < t_fin:
        dt = min(0.6 * dx / np.sqrt(G * max(h.max(), 0.1)), t_fin - t)
        eta = z + h
        qx[:, 1:-1] = cara(qx[:, 1:-1], eta[:, :-1], eta[:, 1:], zx, dt)
        qy[1:-1] = cara(qy[1:-1], eta[:-1], eta[1:], zy, dt)
        k = np.sqrt(pendiente) / n
        qx[:, 0] = -k * h[:, 0] ** (5 / 3) if "O" in abiertos else 0
        qx[:, -1] = k * h[:, -1] ** (5 / 3) if "E" in abiertos else 0
        qy[0] = -k * h[0] ** (5 / 3) if "N" in abiertos else 0
        qy[-1] = k * h[-1] ** (5 / 3) if "S" in abiertos else 0
        # Ninguna celda puede ceder más agua de la que tiene.
        fuera = (np.maximum(qx[:, 1:], 0) + np.maximum(-qx[:, :-1], 0)
                 + np.maximum(qy[1:], 0) + np.maximum(-qy[:-1], 0)) * dt / dx
        r = np.minimum(1.0, h / np.maximum(fuera, 1e-12))
        rx, ry = np.ones_like(qx), np.ones_like(qy)
        rx[:, 1:] = np.where(qx[:, 1:] > 0, r, 1.0)
        rx[:, :-1] = np.where(qx[:, :-1] < 0, r, rx[:, :-1])
        ry[1:] = np.where(qy[1:] > 0, r, 1.0)
        ry[:-1] = np.where(qy[:-1] < 0, r, ry[:-1])
        qx *= rx
        qy *= ry
        h += dt / dx * (qx[:, :-1] - qx[:, 1:] + qy[:-1] - qy[1:])
        h = np.maximum(h, 0)
        if entra:
            h[fuente] += entra * dt
            entrado += caudal * dt
        s = (qx[:, -1].sum() - qx[:, 0].sum() + qy[-1].sum() - qy[0].sum()) * dx
        sale += s * dt
        t += dt
        hmax = np.maximum(hmax, h)
        if parada is not None and mojado is None and h[parada].max() > 0.05:
            mojado = t
        if t >= prox:
            serie.append((round(t, 1), round(float(h.sum() * dx * dx), 1), round(float(s), 3)))
            prox += max(t_fin / 60, 1)
    v = h.sum() * dx * dx
    return {"h": h, "hmax": hmax, "serie": serie, "t_calzada_s": mojado,
            "error_masa_m3": float(v - (v0 + entrado - sale)), "volumen_m3": float(v), "entrado_m3": entrado}


def barrera(z, x, y, centro, eje, largo, ancho, cota, abertura=0.0, s_abertura=5.0):
    """Terreno con el tablero como muro a `cota`, y un hueco de `abertura` metros centrado en el surco."""
    s = (x - centro[0]) * eje[0] + (y - centro[1]) * eje[1]
    t = (x - centro[0]) * eje[1] - (y - centro[1]) * eje[0]
    muro = (np.abs(s) <= largo / 2) & (np.abs(t) <= ancho / 2)
    hueco = muro & (np.abs(s - s_abertura) <= abertura / 2) if abertura > 0 else np.zeros_like(muro)
    return np.where(muro & ~hueco, np.maximum(z, cota), z), muro, s, t


ZONA = (371890, 4329600, 372330, 4329930)             # EPSG:25831
TABLERO = {"centro": (372133.0, 4329704.5), "eje": (0.49, 0.872), "largo": 54.0, "ancho": 11.0, "cota": 17.3}
CAUDALES = {"10 años": 3.71, "100 años": 12.83, "500 años": 20.63}     # impresos en el proyecto UA-06PO, pág. 48


def cruce(mdt_1m, origen, caudal, abertura, dx=2, n=0.05, t_fin=5400.0, s_abertura=5.0):
    """abertura: None = terreno tal cual (paso abierto); 0 = cerrado; >0 = metros de hueco sin techo."""
    if abertura and abertura < 2 * dx:
        raise ValueError("la malla no resuelve ese hueco: usa dx <= abertura / 2")
    x0, y1 = origen
    a = mdt_1m[y1 - ZONA[3]:y1 - ZONA[1], ZONA[0] - x0:ZONA[2] - x0]
    f, c = a.shape[0] // dx, a.shape[1] // dx
    z = a[:f * dx, :c * dx].reshape(f, dx, c, dx).mean((1, 3))
    y, x = np.mgrid[:f, :c]
    x, y = ZONA[0] + (x + .5) * dx, ZONA[3] - (y + .5) * dx
    zb, muro, s, t = barrera(z, x, y, TABLERO["centro"], TABLERO["eje"], TABLERO["largo"], TABLERO["ancho"],
                             TABLERO["cota"], abertura or 0.0, s_abertura)
    if abertura is None:
        zb = z
    borde = (x > ZONA[2] - 14) & (y < 4329660)
    fuente = borde & (z < z[borde].min() + 0.6)
    calzada = (np.abs(s) < 45) & (np.abs(t) < 3) & (zb > 16.8)
    r = simular(zb, dx, caudal, fuente, n, t_fin, ("N", "O"), parada=calzada)
    arriba = (t > 7) & (t < 12) & (np.abs(s) < 20) & (r["h"] > 0.05)
    abajo = (t < -8) & (t > -14) & (np.abs(s) < 20) & (r["h"] > 0.05)
    nivel = lambda m: round(float(np.median((zb + r["h"])[m])), 2) if m.any() else None  # noqa: E731
    r.update(z=zb, x=x, y=y, nivel_arriba_m=nivel(arriba), nivel_abajo_m=nivel(abajo),
             inundado_m2=int((r["hmax"] > 0.1).sum() * dx * dx))
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mdt", required=True, help=".npy con el MDT a 1 m (filas de norte a sur)")
    p.add_argument("--origen", nargs=2, type=int, default=(371450, 4330400), help="esquina NO, EPSG:25831")
    p.add_argument("--caudal", type=float, required=True)
    p.add_argument("--abertura", default="abierto", help="'abierto', 0 (cerrado) o metros de hueco")
    p.add_argument("--posicion", type=float, default=5.0, help="centro del hueco; 5 = surco más bajo")
    p.add_argument("--dx", type=int, default=2)
    p.add_argument("--n", type=float, default=0.05)
    p.add_argument("--t", type=float, default=5400)
    a = p.parse_args()
    ab = None if a.abertura == "abierto" else float(a.abertura)
    r = cruce(np.load(a.mdt), a.origen, a.caudal, ab, a.dx, a.n, a.t, a.posicion)
    print(json.dumps({"caudal": a.caudal, "abertura": a.abertura, "posicion": a.posicion, "dx": a.dx, "n": a.n,
                      **{k: r[k] for k in ("nivel_arriba_m", "nivel_abajo_m", "t_calzada_s", "volumen_m3",
                                           "inundado_m2", "error_masa_m3")}, "salida_final_m3s": r["serie"][-1][2]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
