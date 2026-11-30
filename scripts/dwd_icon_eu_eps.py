#!/usr/bin/env python3
"""NWP-08: conector directo DWD para ICON-EU-EPS (GRIB2 originales), con Td derivado de qv y ps.

    python scripts/dwd_icon_eu_eps.py --ciclo 2026113012 --pasos 24,48 --out DIR    # necesita eccodes (opcional)

Por qué: Open-Meteo no sirve Td ni HR de ICON-EU-EPS, y su meta.json lleva congelado desde el 06-10-2026
(NWP-06). DWD publica en abierto, por ciclo y paso, ficheros con los 40 miembros en la rejilla icosaédrica:
`t_2m` y `ps` (superficie), `qv` en los niveles de modelo 72–74 y `clat`, `clon` y `hsurf` (invariantes).

Método (APROXIMACIÓN, por validar frente a observación):
- **celda más cercana** a cada punto (`clat`/`clon`); se registran la distancia y la altitud del modelo (`hsurf`)
  frente a la pedida. **No se corrige** la altitud: el dato es el de la celda, tal cual;
- **Td cerca de la superficie** con `qv` del nivel 74 (el más bajo, ≈ 10 m sobre el suelo) y `ps`:
  e = q·p / (0,622 + 0,378·q) y Td por Magnus sobre agua. Es humedad a ~10 m combinada con T a 2 m: el sesgo
  frente a Td a 2 m está **sin medir**;
- **Tw** psicrométrica con la presión `ps` de la celda (`weather_core.wet_bulb_psychro`).
Se guardan los GRIB originales (bz2, tal como los sirve DWD) con su SHA-256 para poder reproducirlo todo.

Las funciones puras (URL, Td, celda más cercana, lectura de listados) no necesitan eccodes; la lectura GRIB sí, y
se importa solo cuando hace falta.
"""
from __future__ import annotations

import argparse
import bz2
import hashlib
import json
import math
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from weather_core import wet_bulb_psychro  # noqa: E402

BASE = "https://opendata.dwd.de/weather/nwp/icon-eu-eps/grib/{hh}/{var}/"
NAMES = {
    "t_2m": "icon-eu-eps_europe_icosahedral_single-level_{c}_{s:03d}_t_2m.grib2.bz2",
    "ps": "icon-eu-eps_europe_icosahedral_single-level_{c}_{s:03d}_ps.grib2.bz2",
    "qv": "icon-eu-eps_europe_icosahedral_model-level_{c}_{s:03d}_74_qv.grib2.bz2",
    "clat": "icon-eu-eps_europe_icosahedral_time-invariant_{c}_clat.grib2.bz2",
    "clon": "icon-eu-eps_europe_icosahedral_time-invariant_{c}_clon.grib2.bz2",
    "hsurf": "icon-eu-eps_europe_icosahedral_time-invariant_{c}_hsurf.grib2.bz2",
}
UTC = timezone.utc


def url(var, cycle: str, step: int | None = None) -> str:
    return BASE.format(hh=cycle[-2:], var=var) + NAMES[var].format(c=cycle, s=step or 0)


def dewpoint_from_q(q_kgkg, p_pa):
    """Td (°C) desde humedad específica y presión. None si falta algo o la humedad no es física."""
    if q_kgkg is None or p_pa is None or q_kgkg <= 0 or p_pa <= 0:
        return None
    e_hpa = q_kgkg * (p_pa / 100) / (0.622 + 0.378 * q_kgkg)
    g = math.log(e_hpa / 6.112)
    return 243.12 * g / (17.62 - g)


def nearest_cells(lats, lons, points):
    """Índice de la celda más cercana (y distancia en km) para cada punto. lats/lons en grados.
    Usa numpy si está; si no, Python puro (lento pero correcto)."""
    out = {}
    try:
        import numpy as np
        la, lo = np.radians(np.asarray(lats)), np.radians(np.asarray(lons))
        for p in points:
            pl, pn = math.radians(p["lat"]), math.radians(p["lon"])
            h = np.sin((la - pl) / 2) ** 2 + np.cos(pl) * np.cos(la) * np.sin((lo - pn) / 2) ** 2
            i = int(np.argmin(h))
            out[p["id"]] = (i, 2 * 6371.0088 * math.asin(math.sqrt(float(h[i]))))
        return out
    except ImportError:
        pass
    for p in points:
        pl, pn = math.radians(p["lat"]), math.radians(p["lon"])
        best = (None, 9e9)
        for i, (a, b) in enumerate(zip(lats, lons)):
            a, b = math.radians(a), math.radians(b)
            h = math.sin((a - pl) / 2) ** 2 + math.cos(pl) * math.cos(a) * math.sin((b - pn) / 2) ** 2
            if h < best[1]:
                best = (i, h)
        out[p["id"]] = (best[0], 2 * 6371.0088 * math.asin(math.sqrt(best[1])))
    return out


def point_record(t_k, ps_pa, q, hsurf_m, dist_km, requested_m):
    t = None if t_k is None else t_k - 273.15
    td = dewpoint_from_q(q, ps_pa)
    if td is not None and t is not None and td > t:
        td = t                                   # saturación: Td no puede superar T (se marca)
        sat = True
    else:
        sat = False
    tw = wet_bulb_psychro(t, td, ps_pa / 100) if None not in (t, td, ps_pa) else None
    return {"t_c": None if t is None else round(t, 2), "td_c": None if td is None else round(td, 2),
            "tw_c": None if tw is None else round(tw, 2), "ps_hpa": None if ps_pa is None else round(ps_pa / 100, 1),
            "td_recortada_a_t": sat, "cota_modelo_m": None if hsurf_m is None else round(hsurf_m),
            "cota_pedida_m": requested_m, "distancia_celda_km": round(dist_km, 2)}


# --- E/S (necesita red y eccodes) --------------------------------------------------------------------------------
def fetch(u, dest: Path) -> tuple[Path, str]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(u, headers={"User-Agent": "MeteoPortinatx-NWP08/0.1 (+research; noncommercial)"})
    with urllib.request.urlopen(req, timeout=180) as r:
        data = r.read()
    dest.write_bytes(data)
    return dest, hashlib.sha256(data).hexdigest()


def read_grib(path_bz2: Path):
    """[(miembro, valores)] de un GRIB2 comprimido con bz2. Miembro = perturbationNumber (0 si no hay)."""
    import eccodes
    raw = bz2.decompress(path_bz2.read_bytes())
    tmp = path_bz2.with_suffix("")
    tmp.write_bytes(raw)
    out = []
    with open(tmp, "rb") as f:
        while True:
            h = eccodes.codes_grib_new_from_file(f)
            if h is None:
                break
            try:
                try:
                    m = eccodes.codes_get(h, "perturbationNumber")
                except eccodes.KeyValueNotFoundError:
                    m = 0
                out.append((int(m), eccodes.codes_get_values(h)))
            finally:
                eccodes.codes_release(h)
    tmp.unlink()
    return out


def run(cycle: str, steps, points, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    originals = {}
    inv = {}
    for v in ("clat", "clon", "hsurf"):
        p, h = fetch(url(v, cycle), out / "originales" / NAMES[v].format(c=cycle))
        originals[p.name] = h
        inv[v] = read_grib(p)[0][1]
    cells = nearest_cells(inv["clat"], inv["clon"], points)
    result = {"modelo": "dwd_icon_eu_eps", "fuente": "DWD Open Data (GRIB2 original)", "ciclo": cycle,
              "inicializacion_estado": "OK_PROVEEDOR", "metodo_td": "qv nivel 74 + ps (aproximación sin validar)",
              "pasos": {}, "originales_sha256": originals}
    for s in steps:
        fields = {}
        for v in ("t_2m", "ps", "qv"):
            p, h = fetch(url(v, cycle, s), out / "originales" / NAMES[v].format(c=cycle, s=s))
            originals[p.name] = h
            fields[v] = dict(read_grib(p))
        members = sorted(set(fields["t_2m"]) & set(fields["ps"]) & set(fields["qv"]))
        result["pasos"][s] = {pt["id"]: {str(m): point_record(float(fields["t_2m"][m][cells[pt["id"]][0]]),
                                                               float(fields["ps"][m][cells[pt["id"]][0]]),
                                                               float(fields["qv"][m][cells[pt["id"]][0]]),
                                                               float(inv["hsurf"][cells[pt["id"]][0]]),
                                                               cells[pt["id"]][1], pt["elevation"])
                                         for m in members} for pt in points}
    (out / f"icon_eu_eps_{cycle}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ciclo", required=True, help="AAAAMMDDHH (00/06/12/18)")
    ap.add_argument("--pasos", default="24", help="horas separadas por comas (0–120)")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    datetime.strptime(a.ciclo, "%Y%m%d%H").replace(tzinfo=UTC)
    import pirineo_meta as pm
    r = run(a.ciclo, [int(x) for x in a.pasos.split(",")], pm._point_coords(), a.out)
    print(f"{len(r['pasos'])} pasos, {len(r['originales_sha256'])} GRIB originales guardados en {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
