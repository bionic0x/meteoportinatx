#!/usr/bin/env python3
"""NWP-07: validación de ciclos directamente contra los proveedores (DWD, ECMWF, NOAA, CMC).

    python scripts/provider_cycles.py [--json salida.json]

Para cada ensemble compara la inicialización que declara Open-Meteo (meta.json) con lo que publica el propio
proveedor en sus servidores abiertos:

| Modelo | Proveedor | Cómo se mira |
|---|---|---|
| ICON-EU-EPS | DWD `opendata.dwd.de/weather/nwp/icon-eu-eps/grib/HH/t_2m/` | ciclo y último paso de los nombres de fichero (completo si llega a +120 h) |
| IFS ENS | ECMWF `data.ecmwf.int/forecasts/AAAAMMDD/HHz/ifs/0p25/enfo/` | índice del paso 0 y del último (360 h a 00/12, 144 h a 06/18) |
| GEFS | NOAA `noaa-gefs-pds` (S3 abierto) | control `gec00` en f000 y f240 (0,25°) |
| GEPS | CMC `dd.weather.gc.ca/AAAAMMDD/WXO-DD/ensemble/geps/grib2/raw/HH/` | carpeta del ciclo y del paso 384 |

Estados por modelo:
- `CONFIRMADO`: el ciclo de Open-Meteo existe en el proveedor y no hay otro completo más reciente;
- `OPENMETEO_RETRASADO`: el proveedor ya tiene completo un ciclo posterior (se da el retraso en horas);
- `NO_ENCONTRADO`: el ciclo que declara Open-Meteo no aparece en el proveedor;
- `META_CONGELADO`: el ciclo declarado es más de un día anterior a todo lo que publica el proveedor;
- `PROVEEDOR_UNKNOWN`: el servidor del proveedor no respondió. No se interpreta como confirmación.
AIGEFS, AIFS ENS y MOGREPS-G no tienen todavía comprobación directa (ruta pública no verificada): `SIN_COMPROBACION`.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
UTC = timezone.utc
UA = {"User-Agent": "MeteoPortinatx-NWP07/0.1 (+research; noncommercial)"}


def _get(url, method="GET", timeout=30):
    req = urllib.request.Request(url, headers=UA, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, (r.read(2_000_000) if method == "GET" else b"")


def exists(url, http=_get) -> bool | None:
    """True/False si el servidor responde; None si no responde (UNKNOWN, no False)."""
    try:
        st, _ = http(url, "HEAD")
        return 200 <= st < 300
    except urllib.error.HTTPError as e:
        return False if e.code in (403, 404) else None
    except Exception:  # noqa: BLE001
        return None


# --- DWD ICON-EU-EPS ------------------------------------------------------------------------------------------
DWD = "https://opendata.dwd.de/weather/nwp/icon-eu-eps/grib/{hh}/t_2m/"
DWD_RE = re.compile(r"_(\d{10})_(\d{3})_t_2m\.grib2\.bz2")


def parse_dwd_listing(html: str):
    """(ciclo, último paso) de un listado de DWD; None si no hay ficheros."""
    found = DWD_RE.findall(html)
    if not found:
        return None
    cyc = max(c for c, _ in found)
    return datetime.strptime(cyc, "%Y%m%d%H").replace(tzinfo=UTC), max(int(s) for c, s in found if c == cyc)


def dwd_cycles(http=_get):
    out, any_ok = [], False
    for hh in ("00", "06", "12", "18"):
        try:
            _, body = http(DWD.format(hh=hh))
        except Exception:  # noqa: BLE001
            continue
        any_ok = True
        r = parse_dwd_listing(body.decode("utf-8", "replace"))
        if r:
            out.append({"ciclo": r[0], "ultimo_paso_h": r[1], "completo": r[1] >= 120})
    return out if any_ok else None


# --- ECMWF IFS ENS -----------------------------------------------------------------------------------------------
ECMWF = "https://data.ecmwf.int/forecasts/{d:%Y%m%d}/{d:%H}z/ifs/0p25/enfo/{d:%Y%m%d%H}0000-{s}h-enfo-ef.index"


def ecmwf_cycles(now, http=_get, days=2):
    out, any_ok = [], False
    for k in range(days * 4):
        c = (now - timedelta(hours=6 * k)).replace(minute=0, second=0, microsecond=0)
        c = c.replace(hour=c.hour - c.hour % 6)
        first = exists(ECMWF.format(d=c, s=0), http)
        if first is None:
            continue
        any_ok = True
        if first:
            last_step = 360 if c.hour in (0, 12) else 144
            out.append({"ciclo": c, "ultimo_paso_h": last_step if exists(ECMWF.format(d=c, s=last_step), http) else None,
                        "completo": bool(exists(ECMWF.format(d=c, s=last_step), http))})
    return out if any_ok else None


# --- NOAA GEFS (S3 abierto) --------------------------------------------------------------------------------------
GEFS = "https://noaa-gefs-pds.s3.amazonaws.com/gefs.{d:%Y%m%d}/{d:%H}/atmos/pgrb2sp25/gec00.t{d:%H}z.pgrb2s.0p25.f{s:03d}"


def gefs_cycles(now, http=_get, days=2):
    out, any_ok = [], False
    for k in range(days * 4):
        c = (now - timedelta(hours=6 * k)).replace(minute=0, second=0, microsecond=0)
        c = c.replace(hour=c.hour - c.hour % 6)
        first = exists(GEFS.format(d=c, s=0), http)
        if first is None:
            continue
        any_ok = True
        if first:
            done = exists(GEFS.format(d=c, s=240), http)
            out.append({"ciclo": c, "ultimo_paso_h": 240 if done else None, "completo": bool(done)})
    return out if any_ok else None


# --- CMC GEPS -----------------------------------------------------------------------------------------------------
GEPS = "https://dd.weather.gc.ca/{d:%Y%m%d}/WXO-DD/ensemble/geps/grib2/raw/"


def geps_cycles(now, http=_get, days=2):
    out, any_ok = [], False
    for k in range(days):
        d = now - timedelta(days=k)
        try:
            _, body = http(GEPS.format(d=d))
        except Exception:  # noqa: BLE001
            continue
        any_ok = True
        for hh in sorted(set(re.findall(r'href="(\d\d)/"', body.decode("utf-8", "replace")))):
            c = d.replace(hour=int(hh), minute=0, second=0, microsecond=0)
            try:
                _, steps = http(GEPS.format(d=d) + f"{hh}/")
                done = '"384/"' in steps.decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                done = None
            out.append({"ciclo": c, "ultimo_paso_h": 384 if done else None, "completo": bool(done)})
    return out if any_ok else None


# --- comparación ---------------------------------------------------------------------------------------------------
def compare(openmeteo_init: datetime | None, provider: list | None) -> dict:
    if provider is None:
        return {"estado": "PROVEEDOR_UNKNOWN"}
    complete = sorted(p["ciclo"] for p in provider if p["completo"])
    present = {p["ciclo"] for p in provider}
    latest = complete[-1] if complete else None
    res = {"ultimo_completo_proveedor": latest.isoformat() if latest else None,
           "ciclos_vistos": sorted(c.isoformat() for c in present)}
    if openmeteo_init is None:
        return {**res, "estado": "SIN_CICLO_OPENMETEO"}
    if present and openmeteo_init < min(present) - timedelta(days=1):
        return {**res, "estado": "META_CONGELADO",
                "nota": "meta.json de Open-Meteo muy anterior a lo que publica el proveedor; los datos pueden ser "
                        "recientes (ver ciclo inferido, NWP-06), pero el ciclo declarado no sirve"}
    if openmeteo_init not in present:
        return {**res, "estado": "NO_ENCONTRADO"}
    if latest and latest > openmeteo_init:
        return {**res, "estado": "OPENMETEO_RETRASADO", "retraso_h": (latest - openmeteo_init).total_seconds() / 3600}
    return {**res, "estado": "CONFIRMADO"}


CHECKS = {"dwd_icon_eu_eps": dwd_cycles, "ecmwf_ifs025_ensemble": ecmwf_cycles, "ncep_gefs_seamless": gefs_cycles,
          "gem_global_ensemble": geps_cycles}
UNCHECKED = ("ecmwf_aifs025_ensemble", "ncep_aigefs025", "ukmo_global_ensemble_20km")


def openmeteo_init(model, fetch_json):
    import pirineo_meta as pm
    url = pm._meta_url(model)
    if not url:
        return None
    try:
        ts = fetch_json(url).get("last_run_initialisation_time")
        return datetime.fromtimestamp(ts, UTC) if isinstance(ts, (int, float)) and not isinstance(ts, bool) else None
    except Exception:  # noqa: BLE001
        return None


def run(now=None, http=_get, fetch_json=None):
    import pirineo_meta as pm
    now = now or datetime.now(UTC)
    fetch_json = fetch_json or pm._get_json
    report = {"comprobado_utc": now.isoformat(timespec="seconds"), "modelos": {}}
    for model, fn in CHECKS.items():
        prov = fn(http) if fn is dwd_cycles else fn(now, http)
        om = openmeteo_init(model, fetch_json)
        report["modelos"][model] = {"openmeteo_init": om.isoformat() if om else None, **compare(om, prov)}
    for model in UNCHECKED:
        om = openmeteo_init(model, fetch_json)
        report["modelos"][model] = {"openmeteo_init": om.isoformat() if om else None, "estado": "SIN_COMPROBACION"}
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    rep = run()
    for m, r in rep["modelos"].items():
        extra = f" (+{r['retraso_h']:.0f} h)" if "retraso_h" in r else ""
        print(f"{m:<28} {r['estado']:<20}{extra} Open-Meteo={r['openmeteo_init']} proveedor={r.get('ultimo_completo_proveedor')}")
    if a.json:
        a.json.write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
