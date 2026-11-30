"""OBS-03: conectores para estaciones Davis (WeatherLink v2 y WeeWX), inertes sin permiso y sin credenciales.

Ninguna petición sale sin las dos llaves:
1. **Permiso** vigente del operador en `permisos/<fuente>.json` (`pirineo.source_permission`): ámbito, atribución,
   intervalo mínimo y vigencia. Sin él, el conector devuelve `INACTIVO` y no consulta nada.
2. **Credenciales** (solo WeatherLink) en el entorno: `WEATHERLINK_API_KEY` y `WEATHERLINK_API_SECRET`. Nunca en
   el repositorio ni en registros. WeeWX solo lee una URL pública que el operador indique en el permiso
   (variable `WEEWX_<FUENTE>_URL`), con su autorización.

Salida normalizada por observación (SI; un campo ausente es None, nunca 0):
`{"estacion", "ts_utc", "t_c", "hr_pct", "td_c", "p_estacion_hpa", "p_nivel_mar_hpa", "lluvia_1h_mm",
"viento_ms", "racha_ms", "dir_grados", "fuente", "formato"}`.

Las correspondencias de campos de WeatherLink v2 siguen la documentación pública del API
(`weatherlink.github.io/v2-api`): unidades imperiales (°F, mph, inHg, pulgadas). Hasta probarlas con una respuesta
real de un operador, son **SUPUESTO**; las pruebas usan respuestas sintéticas con esa forma.
"""
from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

UTC = timezone.utc
WEATHERLINK_API = "https://api.weatherlink.com/v2"


def f_to_c(x):
    return None if x is None else round((float(x) - 32) * 5 / 9, 2)


def mph_to_ms(x):
    return None if x is None else round(float(x) * 0.44704, 2)


def inhg_to_hpa(x):
    return None if x is None else round(float(x) * 33.8639, 1)


def _num(x):
    """Número o None. Acepta coma decimal (WeeWX en locales europeos); '--', '' o 'N/A' son ausentes."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x) if x == x else None
    s = str(x).strip().replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _blank():
    return {k: None for k in ("t_c", "hr_pct", "td_c", "p_estacion_hpa", "p_nivel_mar_hpa", "lluvia_1h_mm",
                              "viento_ms", "racha_ms", "dir_grados")}


# --- WeatherLink v2 -------------------------------------------------------------------------------------------
def parse_weatherlink_current(payload: dict, station: str) -> dict:
    """`/current/{station_id}`: toma el ISS (temperatura y HR) y el barómetro. Varios ISS → el primero, declarado."""
    obs, ts, notes = _blank(), None, []
    iss_seen = 0
    for sensor in payload.get("sensors") or []:
        for d in sensor.get("data") or []:
            if "temp" in d or "hum" in d:
                iss_seen += 1
                if iss_seen > 1:
                    continue
                ts = ts or d.get("ts")
                obs["t_c"] = f_to_c(_num(d.get("temp")))
                obs["hr_pct"] = _num(d.get("hum"))
                obs["td_c"] = f_to_c(_num(d.get("dew_point")))
                obs["viento_ms"] = mph_to_ms(_num(d.get("wind_speed_avg_last_10_min", d.get("wind_speed_last"))))
                obs["racha_ms"] = mph_to_ms(_num(d.get("wind_speed_hi_last_10_min")))
                obs["dir_grados"] = _num(d.get("wind_dir_scalar_avg_last_10_min", d.get("wind_dir_last")))
                obs["lluvia_1h_mm"] = _num(d.get("rainfall_last_60_min_mm"))
            if "bar_absolute" in d or "bar_sea_level" in d:
                obs["p_estacion_hpa"] = inhg_to_hpa(_num(d.get("bar_absolute")))
                obs["p_nivel_mar_hpa"] = inhg_to_hpa(_num(d.get("bar_sea_level")))
                ts = ts or d.get("ts")
    if iss_seen > 1:
        notes.append(f"{iss_seen} sensores de temperatura; se usa el primero")
    if ts is None:
        raise ValueError("respuesta de WeatherLink sin marca de tiempo")
    return {"estacion": station, "ts_utc": datetime.fromtimestamp(int(ts), UTC).isoformat(), **obs,
            "fuente": "weatherlink", "formato": "weatherlink-v2-current", "notas": notes}


def weatherlink_request(station_id: str, env=None) -> urllib.request.Request:
    """La clave va en la URL (así lo exige el API) y el secreto en una cabecera; ninguno se registra."""
    env = env if env is not None else os.environ
    key, secret = env.get("WEATHERLINK_API_KEY"), env.get("WEATHERLINK_API_SECRET")
    if not key or not secret:
        raise PermissionError("faltan WEATHERLINK_API_KEY / WEATHERLINK_API_SECRET")
    url = f"{WEATHERLINK_API}/current/{urllib.parse.quote(str(station_id))}?" + urllib.parse.urlencode({"api-key": key})
    return urllib.request.Request(url, headers={"X-Api-Secret": secret, "User-Agent": "MeteoPortinatx-OBS03/0.1"})


# --- WeeWX (plantilla SteelSeries «gauge-data.txt», muy extendida) -------------------------------------------
WIND_TO_MS = {"m/s": 1.0, "km/h": 1 / 3.6, "mph": 0.44704, "kts": 0.514444, "knots": 0.514444}
PRESS_TO_HPA = {"hpa": 1.0, "mb": 1.0, "inhg": 33.8639, "kpa": 10.0}
RAIN_TO_MM = {"mm": 1.0, "in": 25.4}


def parse_weewx_gauge(payload: dict, station: str, tz_offset_h: float | None) -> dict:
    """`gauge-data.txt`. La hora viene en `timeUTC` («AAAA,MM,DD,hh,mm,ss»); si falta, solo se acepta con el
    desfase horario confirmado por el operador (`tz_offset_h`). Sin eso, error: no se adivina la zona."""
    obs = _blank()
    tu = (payload.get("tempunit") or "C").upper().strip("°")
    t, dew = _num(payload.get("temp")), _num(payload.get("dew"))
    obs["t_c"] = (f_to_c(t) if tu == "F" else t)
    obs["td_c"] = (f_to_c(dew) if tu == "F" else dew)
    obs["hr_pct"] = _num(payload.get("hum"))
    wk = WIND_TO_MS.get((payload.get("windunit") or "").lower())
    if wk is None:
        raise ValueError("unidad de viento desconocida en WeeWX")
    for src, dst in (("wspeed", "viento_ms"), ("wgust", "racha_ms")):
        v = _num(payload.get(src))
        obs[dst] = None if v is None else round(v * wk, 2)
    obs["dir_grados"] = _num(payload.get("bearing"))
    pk = PRESS_TO_HPA.get((payload.get("pressunit") or "").lower())
    if pk is None:
        raise ValueError("unidad de presión desconocida en WeeWX")
    p = _num(payload.get("press"))
    obs["p_nivel_mar_hpa"] = None if p is None else round(p * pk, 1)      # la plantilla publica la reducida
    rk = RAIN_TO_MM.get((payload.get("rainunit") or "").lower())
    rr = _num(payload.get("rfall1h", None))                                 # no estándar: solo si existe
    obs["lluvia_1h_mm"] = None if rr is None or rk is None else round(rr * rk, 2)
    if payload.get("timeUTC"):
        y, mo, d, h, mi, s = (int(x) for x in str(payload["timeUTC"]).split(","))
        ts = datetime(y, mo, d, h, mi, s, tzinfo=UTC)
    elif tz_offset_h is not None and payload.get("date"):
        raise ValueError("solo hay hora local; formato no implementado sin timeUTC")
    else:
        raise ValueError("WeeWX sin timeUTC ni desfase confirmado: no se adivina la zona horaria")
    return {"estacion": station, "ts_utc": ts.isoformat(), **obs, "fuente": "weewx",
            "formato": "weewx-steelseries-gauge-data", "notas": []}


# --- puerta común ---------------------------------------------------------------------------------------------
def fetch_station(source: str, station: str, kind: str, *, permission=None, env=None, opener=None,
                  last_fetch: dict | None = None, now=None) -> dict:
    """Devuelve {"estado": "OK"|"INACTIVO"|"ESPERA"|"UNKNOWN", ...}. Sin permiso o sin credenciales, INACTIVO y
    sin red. Respeta el intervalo mínimo del permiso (`last_fetch`: {(fuente, estación): epoch})."""
    env = env if env is not None else os.environ
    if permission is None:
        from pirineo import source_permission
        permission = source_permission(source)
    if not permission.get("activo"):
        return {"estado": "INACTIVO", "motivo": permission.get("motivo", "sin permiso")}
    now = now if now is not None else time.time()
    key = (source, station)
    if last_fetch is not None and key in last_fetch:
        wait = permission["intervalo_min"] * 60 - (now - last_fetch[key])
        if wait > 0:
            return {"estado": "ESPERA", "motivo": f"intervalo mínimo del permiso: faltan {int(wait)} s"}
    try:
        if kind == "weatherlink":
            req = weatherlink_request(station, env)
        elif kind == "weewx":
            url = env.get(f"WEEWX_{source.upper()}_URL")
            if not url:
                return {"estado": "INACTIVO", "motivo": f"falta WEEWX_{source.upper()}_URL"}
            req = urllib.request.Request(url, headers={"User-Agent": "MeteoPortinatx-OBS03/0.1"})
        else:
            raise ValueError("tipo de conector desconocido")
    except PermissionError as exc:
        return {"estado": "INACTIVO", "motivo": str(exc)}
    try:
        with (opener or urllib.request.urlopen)(req, timeout=30) as r:
            payload = json.loads(r.read(2_000_001))
        obs = (parse_weatherlink_current(payload, station) if kind == "weatherlink"
               else parse_weewx_gauge(payload, station, None))
    except Exception as exc:  # noqa: BLE001 — sin dato es UNKNOWN, no calma; nunca se imprime la URL con la clave
        return {"estado": "UNKNOWN", "motivo": type(exc).__name__}
    if last_fetch is not None:
        last_fetch[key] = now
    return {"estado": "OK", "observacion": {**obs, "atribucion": permission.get("atribucion")}}
