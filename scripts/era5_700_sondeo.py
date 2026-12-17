#!/usr/bin/env python3
"""Rumbo y velocidad del viento a 700 hPa de ERA5 sobre el Pirineo oriental, con el formato del sondeo de Barcelona.

Para repetir los contrastes del relieve con un rumbo que no dependa del sondeo de Barcelona (150–250 km). Pide
al CDS u y v a 700 hPa a las 00 y 12 UTC, de noviembre a abril de 2009–10 a 2025–26, en la caja de GEO-07, y
escribe la media vectorial de la caja como {'AAAA-MM-DDTHH': [rumbo °, m/s]}. Es el mismo formato que la caché
del sondeo IGRA2, así que los scripts de contraste lo leen con --sondeos.

No repite trabajo:
  1. lee lo que ya hay en --cache (ficheros .nc de ejecuciones anteriores);
  2. revisa los trabajos de la cuenta del CDS (en cola, en curso o terminados) que pidieron estas mismas
     variables, nivel, horas y caja; descarga los terminados y espera a los pendientes, sin volver a enviarlos;
  3. solo envía lo que falte, en bloques de POR_BLOQUE temporadas (el CDS rechaza las 17 de una vez por coste).
     Envía varios a la vez, pero si el CDS rechaza uno mientras otros esperan, baja el número de trabajos
     simultáneos y lo reenvía cuando se libere un hueco; si lo rechaza estando solo, lo parte en dos. Imprime
     siempre el motivo que da el CDS. La última temporada se pide con sus meses exactos, sin meses futuros.
Si se agota --max-min sale con código 3 y lo descargado queda en la caché; la siguiente ejecución se engancha a
los trabajos que siguen en cola. Un resultado caducado se vuelve a pedir y su trabajo no se reutiliza más. Ante un
rechazo permanente (licencia, petición inválida) o más de MAX_RECHAZOS en una ejecución sale con código 5 sin
insistir.

Credenciales: CDSAPI_URL y CDSAPI_KEY del entorno, que define el titular; este script no las imprime ni las
escribe. Hay que aceptar en la web del CDS la licencia de «reanalysis-era5-pressure-levels».

    python scripts/era5_700_sondeo.py --cache /ruta/fuera/del/repo --out era5_700_pirineo.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import time
from pathlib import Path

DATASET = "reanalysis-era5-pressure-levels"
AREA = [43.05, 1.20, 42.15, 2.60]            # [N, W, S, E], la caja de scripts/geo07_cds.py
MESES = ("11", "12", "01", "02", "03", "04")
VARIABLES = ["u_component_of_wind", "v_component_of_wind"]
POR_BLOQUE = 4      # temporadas por petición: ~3 700 campos; las 17 temporadas de una vez (~13 400) superan el límite de coste del CDS
FALLIDOS = ("failed", "rejected", "dismissed", "deleted")


def peticion(y: int, meses: tuple[str, ...] = MESES) -> dict:
    return {"product_type": ["reanalysis"], "variable": list(VARIABLES),
            "pressure_level": ["700"], "year": [str(y)], "month": list(meses),
            "day": [f"{d:02d}" for d in range(1, 32)], "time": ["00:00", "12:00"], "area": AREA,
            "data_format": "netcdf", "download_format": "unarchived"}


def peticion_unica(desde: int, hasta: int) -> dict:
    """Una petición para las temporadas desde..hasta (años desde..hasta+1, los seis meses; se filtra al leer)."""
    r = peticion(desde, MESES)
    r["year"] = [str(y) for y in range(desde, hasta + 2)]
    return r


def bloques(desde: int, hasta: int, n: int = POR_BLOQUE) -> list[tuple[int, int]]:
    return [(y, min(y + n - 1, hasta)) for y in range(desde, hasta + 1, n)]


def peticiones(temporada: int) -> list[tuple[str, dict]]:
    """Dos peticiones por temporada con los meses exactos: noviembre–diciembre de y y enero–abril de y+1."""
    return [(f"{temporada}-11-12", peticion(temporada, ("11", "12"))),
            (f"{temporada + 1}-01-04", peticion(temporada + 1, ("01", "02", "03", "04")))]


def unidades_temporada(y: int) -> set[tuple[int, int]]:
    """Meses (año, mes) de la temporada y: noviembre–diciembre de y y enero–abril de y+1."""
    return {(y, 11), (y, 12)} | {(y + 1, m) for m in (1, 2, 3, 4)}


def _lista(v) -> list[str]:
    return [str(x) for x in (v if isinstance(v, (list, tuple)) else [v])]


def cubre(req: dict) -> set[tuple[int, int]]:
    """Meses que cubre una petición compatible con la nuestra (variables, nivel, horas, días y caja); si no, vacío."""
    try:
        if sorted(_lista(req.get("variable"))) != sorted(VARIABLES):
            return set()
        if _lista(req.get("pressure_level")) != ["700"]:
            return set()
        if not {"00:00", "12:00"} <= {h[:5] for h in _lista(req.get("time"))}:
            return set()
        area = [float(x) for x in _lista(req.get("area"))]
        if len(area) != 4 or any(abs(x - y) > 0.01 for x, y in zip(area, AREA)):
            return set()
        if len(_lista(req.get("day"))) < 31:
            return set()
        return {(int(y), int(m)) for y in _lista(req.get("year")) for m in _lista(req.get("month"))}
    except (TypeError, ValueError, AttributeError):
        return set()


def plan(desde: int, hasta: int, cubierto: set[tuple[int, int]], n: int = POR_BLOQUE) -> list[tuple[int, int]]:
    """Bloques de temporadas con algún mes sin cubrir (ni en caché ni en trabajos del CDS)."""
    return [(y0, y1) for y0, y1 in bloques(desde, hasta, n)
            if any(not unidades_temporada(y) <= cubierto for y in range(y0, y1 + 1))]


# Piezas de trabajo: ("b", y0, y1) es un bloque de temporadas; ("m", año, meses) son meses exactos de un año.
def piezas(desde: int, hasta: int, cubierto: set[tuple[int, int]], anio_actual: int) -> list[tuple]:
    """Lo que hay que pedir. Un bloque que llega al año en curso se pide por meses exactos: sin meses futuros."""
    out = []
    for y0, y1 in plan(desde, hasta, cubierto):
        if y1 + 1 < anio_actual:
            out.append(("b", y0, y1))
            continue
        for y in range(y0, y1 + 1):
            for _, req in peticiones(y):
                meses = cubre(req)
                if not meses <= cubierto:
                    out.append(("m", int(req["year"][0]), tuple(req["month"])))
    return out


def peticion_de(p: tuple) -> dict:
    return peticion_unica(p[1], p[2]) if p[0] == "b" else peticion(p[1], p[2])


def parte(p: tuple) -> list[tuple]:
    """Divide una pieza que el CDS rechaza estando sola: bloque en dos mitades, temporada en sus dos peticiones."""
    if p[0] == "b" and p[2] > p[1]:
        mitad = (p[1] + p[2]) // 2
        return [("b", p[1], mitad), ("b", mitad + 1, p[2])]
    if p[0] == "b":
        return [("m", int(r["year"][0]), tuple(r["month"])) for _, r in peticiones(p[1])]
    return []


def motivo(r) -> str:
    """Motivo del rechazo según el CDS (título y detalle); nunca incluye credenciales (van en una cabecera)."""
    try:
        r.results_ready
    except Exception as e:                    # requests.HTTPError (4xx con JSON) o ProcessingFailedError
        partes = []
        try:
            j = e.response.json()
            partes = [str(j[k]) for k in ("title", "detail") if j.get(k)]
        except Exception:
            pass
        texto = " ".join(" ".join(partes).split()) if partes else " ".join(str(e).split())[-400:]
        return texto[:600] or type(e).__name__
    return "sin motivo"


PERMANENTE = ("licen", "terms of use", "invalid request", "not valid")   # «too large»/coste no: eso se parte
MAX_RECHAZOS = 8            # por ejecución: ante un rechazo que no se arregla partiendo, no se insiste sin fin


def piezas_de_meses(meses: set[tuple[int, int]]) -> list[tuple]:
    """Piezas ("m", año, meses) que piden exactamente esos meses."""
    por_anio: dict[int, list[str]] = {}
    for y, m in sorted(meses):
        por_anio.setdefault(y, []).append(f"{m:02d}")
    return [("m", y, tuple(ms)) for y, ms in sorted(por_anio.items())]


def a_sondeo(u: float, v: float) -> list[float]:
    return [round((math.degrees(math.atan2(-u, -v)) % 360.0), 1), round(math.hypot(u, v), 2)]


def lee_todo(nc: Path) -> dict[str, list[float]]:
    """Todos los instantes de noviembre a abril a las 00 y 12 UTC del fichero."""
    import numpy as np
    from netCDF4 import Dataset, num2date
    out = {}
    with Dataset(nc) as ds:
        tname = "valid_time" if "valid_time" in ds.variables else "time"
        tv = ds.variables[tname]
        fechas = num2date(tv[:], tv.units, only_use_cftime_datetimes=False)
        u = np.ma.filled(np.ma.asarray(ds.variables["u"][:], float), np.nan)    # relleno → NaN, no número
        v = np.ma.filled(np.ma.asarray(ds.variables["v"][:], float), np.nan)
        while u.ndim > 3:                                  # quita la dimensión de nivel (uno solo)
            u, v = u[:, 0], v[:, 0]
        for i, f in enumerate(fechas):
            if f.month in (11, 12, 1, 2, 3, 4) and f.hour in (0, 12):
                out[f"{f.year:04d}-{f.month:02d}-{f.day:02d}T{f.hour:02d}"] = a_sondeo(float(np.nanmean(u[i])),
                                                                                        float(np.nanmean(v[i])))
    return out


def lee(nc: Path, temporada: int) -> dict[str, list[float]]:
    return {k: v for k, v in lee_todo(nc).items() if (int(k[:4]), int(k[5:7])) in unidades_temporada(temporada)}


def meses_en(serie: dict[str, list[float]]) -> set[tuple[int, int]]:
    """Meses con datos casi completos (≥ 54 instantes: dos al día en ≥ 27 días)."""
    cuenta: dict[tuple[int, int], int] = {}
    for k in serie:
        m = (int(k[:4]), int(k[5:7]))
        cuenta[m] = cuenta.get(m, 0) + 1
    return {m for m, c in cuenta.items() if c >= 54}


def trabajos_previos(cliente, excluidos: set[str] = frozenset()) -> list:
    """Trabajos de la cuenta para este conjunto de datos que no han fallado, del más reciente al más antiguo.
    `excluidos`: trabajos «successful» cuyo resultado ya no se pudo descargar (caducado)."""
    jobs = cliente.get_jobs(limit=100, sortby="-created", status=["accepted", "running", "successful"])
    out = []
    for j in jobs.json.get("jobs", []):
        if j.get("processID") != DATASET or j.get("jobID") in excluidos:
            continue
        try:
            out.append(cliente.get_remote(j["jobID"]))
        except Exception as e:              # un trabajo borrado o caducado no debe parar el resto
            print(f"trabajo {j.get('jobID')}: no se puede consultar ({type(e).__name__})")
    return out


def espera(cliente, cache: Path, pendientes: dict, por_enviar: list, serie: dict, necesarios: set,
           limite: int, max_min: float, sondeo_s: float, t0: float, dormir=time.sleep) -> dict:
    """Bucle de envío y descarga. Sale con 3 si se agota el tiempo; devuelve la serie si no queda nada.
    Lo que no se puede usar (descarga caducada, trabajo previo fallido) vuelve a pedirse por meses exactos."""
    limite = max(1, limite)
    mia: dict[str, tuple] = {}                  # trabajo enviado aquí → su pieza, para reenviarla o partirla
    invalidos = cache / "trabajos_invalidos.json"
    rechazos = 0

    def recupera(rid, r, por_que):
        """Devuelve a la cola lo que pedía un trabajo inservible; un previo caducado no se vuelve a reutilizar."""
        p = mia.pop(rid, None)
        trozos = [p] if p else piezas_de_meses(cubre(getattr(r, "request", {}) or {}) & necesarios
                                               - (meses_en(serie) & necesarios))
        por_enviar.extend(t for t in trozos if t not in por_enviar)
        print(f"{rid}: {por_que}; se vuelve a pedir {trozos}", flush=True)

    while True:
        rechazados = []
        while por_enviar and len(pendientes) < limite:
            p = por_enviar.pop(0)
            try:
                r = cliente.submit(DATASET, peticion_de(p))
            except Exception as e:               # p. ej. 403 «cost limits exceeded» al enviar
                razon = " ".join(str(getattr(e, "response", None) and e.response.text or e).split())[:600]
                print(f"rechazado al enviar {p}: {razon}", flush=True)
                rechazados.append(("envío", p, razon))
                break
            pendientes[r.request_id] = r
            mia[r.request_id] = p
            print(f"enviado {p}: {r.request_id}", flush=True)
        for rid, r in list(pendientes.items()):
            estado = r.status
            if estado == "successful":
                destino = cache / f"era5_700_{rid}.nc"
                tmp = destino.with_suffix(".part")
                del pendientes[rid]
                try:
                    r.download(str(tmp))
                except Exception as e:           # resultado caducado o descarga cortada
                    try:
                        viejos = set(json.loads(invalidos.read_text())) if invalidos.exists() else set()
                        invalidos.write_text(json.dumps(sorted(viejos | {rid})))
                    except (OSError, ValueError):
                        pass
                    recupera(rid, r, f"no se puede descargar ({type(e).__name__})")
                    continue
                tmp.rename(destino)
                serie.update(lee_todo(destino))
                mia.pop(rid, None)
                print(f"{rid}: descargado", flush=True)
            elif estado in FALLIDOS:
                del pendientes[rid]
                razon = motivo(r)
                print(f"{rid}: {estado} en el CDS: {razon}", flush=True)
                if rid not in mia:               # trabajo previo: se piden sus meses de nuevo
                    recupera(rid, r, "trabajo previo inservible")
                else:
                    rechazados.append((rid, mia.pop(rid), razon))
        if rechazados:
            rechazos += len(rechazados)
            permanente = any(k in razon.lower() for _, _, razon in rechazados for k in PERMANENTE)
            if permanente or rechazos > MAX_RECHAZOS:
                print(f"rechazo que no se arregla reenviando o partiendo ({rechazos} en esta ejecución); "
                      "se para sin insistir. Revisa el motivo de arriba.", flush=True)
                raise SystemExit(5)
            if pendientes or len(rechazados) > 1:  # había cola: el límite es menor; se reenvían en su orden
                limite = max(1, len(pendientes))
                por_enviar[:0] = [p for _, p, _ in rechazados]
                print(f"  límite de trabajos simultáneos: {limite}; se reenvían al liberarse un hueco", flush=True)
            elif trozos := parte(rechazados[0][1]):  # solo y rechazado: más pequeño
                por_enviar[:0] = trozos
                print(f"  rechazado estando solo: se parte en {trozos}", flush=True)
            else:
                print(f"  {rechazados[0][1]} no se puede partir más; queda sin pedir", flush=True)
        if meses_en(serie) & necesarios >= necesarios or (not pendientes and not por_enviar):
            return serie
        if (time.monotonic() - t0) / 60 > max_min:
            print(f"tiempo agotado: {len(pendientes)} trabajos siguen en el CDS (la próxima ejecución se engancha "
                  f"a ellos) y {len(por_enviar)} piezas sin enviar (se recalculan)", flush=True)
            raise SystemExit(3)
        dormir(sondeo_s)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--desde", type=int, default=2009)
    ap.add_argument("--hasta", type=int, default=2025, help="temporada inicial de la última (2025 = 2025-26)")
    ap.add_argument("--max-min", type=float, default=320.0, help="minutos de espera como máximo antes de salir")
    ap.add_argument("--simultaneos", type=int, default=3, help="trabajos del CDS a la vez como máximo al empezar")
    ap.add_argument("--sondeo-s", type=float, default=60.0, help="segundos entre consultas de estado")
    a = ap.parse_args()
    if a.simultaneos < 1:
        ap.error("--simultaneos debe ser 1 o más")
    t0 = time.monotonic()
    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    necesarios = set().union(*(unidades_temporada(y) for y in range(a.desde, a.hasta + 1)))

    # 1. Lo que ya hay en la caché.
    serie: dict[str, list[float]] = {}
    for nc in sorted(cache.glob("*.nc")):
        try:
            serie.update(lee_todo(nc))
        except Exception as e:
            print(f"{nc.name}: no se puede leer ({type(e).__name__}); se ignora")
    hecho = meses_en(serie) & necesarios
    print(f"caché: {len(hecho)} de {len(necesarios)} meses", flush=True)

    from ecmwf.datastores import Client
    cliente = Client(url=os.environ.get("CDSAPI_URL"), key=os.environ.get("CDSAPI_KEY"), progress=False)

    # 2. Trabajos que esta cuenta ya envió al CDS (de ejecuciones anteriores, también canceladas).
    pendientes: dict[str, object] = {}
    cubierto = set(hecho)
    inv = cache / "trabajos_invalidos.json"
    try:
        excluidos = set(json.loads(inv.read_text())) if inv.exists() else set()
    except (OSError, ValueError):
        excluidos = set()
    for r in trabajos_previos(cliente, excluidos):
        meses = cubre(r.request) & necesarios
        if not meses or meses <= cubierto:
            continue
        pendientes[r.request_id] = r
        cubierto |= meses
    print(f"trabajos previos reutilizados: {len(pendientes)}; meses cubiertos con caché y CDS: "
          f"{len(cubierto)} de {len(necesarios)}", flush=True)

    # 3 y 4. Envía lo que falte sin pasar del límite de trabajos simultáneos; descarga según van terminando.
    por_enviar = piezas(a.desde, a.hasta, cubierto, dt.datetime.now(dt.timezone.utc).year)
    print(f"por enviar: {len(por_enviar)} piezas", flush=True)
    serie = espera(cliente, cache, pendientes, por_enviar, serie, necesarios, a.simultaneos, a.max_min,
                   a.sondeo_s, t0)

    faltan = sorted(necesarios - (meses_en(serie) & necesarios))
    if faltan:
        print(f"faltan {len(faltan)} meses, p. ej. {faltan[:4]}; relanza para pedirlos")
        raise SystemExit(4)
    serie = {k: v for k, v in serie.items() if (int(k[:4]), int(k[5:7])) in necesarios}
    Path(a.out).write_text(json.dumps(dict(sorted(serie.items()))), encoding="utf-8")
    print(f"{a.out}: {len(serie)} instantes, {len(necesarios)} meses")


if __name__ == "__main__":
    main()
