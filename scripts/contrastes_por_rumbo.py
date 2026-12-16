#!/usr/bin/env python3
"""Repite todos los contrastes del relieve con una serie de rumbo dada (sondeo de Barcelona o ERA5 a 700 hPa).

No ajusta nada: evalúa las configuraciones fijadas en el experimento (actual, prudente, elegida y esquinas del
rango) en las cuatro redes, con el rumbo que se le pase en --sondeos:
  - XEMA, espesor (Malniu, Cadí Nord, Núria, Ulldeter): las estaciones del ajuste;
  - Météo-France, espesor (nivosas y estaciones de scripts/contraste_independiente_relieve.py);
  - Météo-France, precipitación (14 estaciones de scripts/experimento_recalibracion_relieve.py);
  - SMA de Andorra, espesor y precipitación (scripts/contraste_sma_andorra.py, desde su caché).
Con el sondeo de Barcelona reproduce las cifras publicadas; con ERA5 dice si dependen del sondeo.

Uso (fuera de CI):
  python3 scripts/contrastes_por_rumbo.py --sondeos era5_700_pirineo.json --etiqueta era5 \
      --dem-dir DIR_GLO90 --mf-dir DIR_Q_RR --nieve-dir DIR_Q_AUTRES --sma-cache DIR_SMA [--xema-cache f.json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


sma = _mod("sma", ROOT / "scripts" / "contraste_sma_andorra.py")
ci, exp, efi = sma.ci, sma.exp, sma.efi


def espesor_xema(cache: Path | None) -> dict[str, dict[str, float]]:
    if cache and cache.exists():
        return json.loads(cache.read_text())
    codigos = sorted({c for k, e in efi.ESTACIONES.items() for c in [k] + e.get("incluye", [])})
    esp = efi.descarga_espesor(codigos, "2009-10-31")
    for k, e in efi.ESTACIONES.items():
        for extra in e.get("incluye", []):
            for d, v in esp.get(extra, {}).items():
                esp.setdefault(k, {}).setdefault(d, v)
    esp = {k: esp.get(k, {}) for k in efi.ESTACIONES}
    if cache:
        cache.write_text(json.dumps(esp))
    return esp


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sondeos", required=True)
    ap.add_argument("--etiqueta", required=True, help="p. ej. bcn o era5")
    ap.add_argument("--dem-dir", required=True)
    ap.add_argument("--mf-dir", required=True)
    ap.add_argument("--nieve-dir", required=True)
    ap.add_argument("--sma-cache", required=True)
    ap.add_argument("--xema-cache")
    ap.add_argument("--out")
    a = ap.parse_args()
    out = Path(a.out or ROOT / "docs" / "datos" / "experimentos" / f"contrastes-rumbo-{a.etiqueta}.json")
    sondeos = {k: tuple(v) for k, v in json.loads(Path(a.sondeos).read_text()).items()}
    flujo = efi.flujo_diario(sondeos)
    oro = json.loads((ROOT / "src" / "pirineo_orografia.json").read_text(encoding="utf-8"))["puntos"]

    redes = {}          # red → {estación: (punto, relativa)}
    xe = espesor_xema(Path(a.xema_cache) if a.xema_cache else None)
    redes["xema_espesor"] = {k: (e["punto"], efi.eficiencia(xe[k], flujo)) for k, e in efi.ESTACIONES.items()}
    nieve = ci.lee_nieve(a.nieve_dir)
    redes["mf_espesor"] = {k: (p, efi.eficiencia(nieve[k], flujo)) for k, (_, p) in ci.NIVOSAS.items()}
    rr = exp.lee_mf(a.mf_dir)
    redes["mf_precipitacion"] = {k: (p, exp.eficiencia_rr(rr[k], flujo)) for k, (_, p) in exp.MF_CONTROL.items()}
    s_esp, s_rr = {}, {}
    for k, (_, _, p, _) in sma.ESTACIONES.items():
        e_all, r_all = {}, {}
        for y in sma.TEMPORADAS:
            e, r = sma.series(sma.descarga(k, y, Path(a.sma_cache)))
            e_all.update(e)
            r_all.update(r)
        s_esp[k] = (p, efi.eficiencia(e_all, flujo) if e_all else {"estado": "UNKNOWN"})
        s_rr[k] = (p, exp.eficiencia_rr(r_all, flujo) if r_all else None)
    redes["sma_espesor"], redes["sma_precipitacion"] = s_esp, s_rr

    def relativa(ef, red):
        if red.endswith("precipitacion"):
            return ef
        if not ef or ef.get("estado") != "OK" or sum(ef["dias"].values()) < sma.MIN_DIAS or ef.get("cm_total", 0) < 100:
            return None
        return ef["relativa"]

    lats, lons, z = exp.dem_grid(a.dem_dir)
    dx = exp.DOMAIN["step"] * 111320 * math.cos(math.radians(42.5))
    dy = exp.DOMAIN["step"] * 111320
    puntos = {p for red in redes.values() for p, _ in red.values()}
    taus = sorted({c[2] for c in ci.CONFIGS.values()} | {exp.TAU_BASE})
    base = {}
    for d in exp.DIRS:
        for tf in (taus if d in exp.NIEVE_FRIA else (exp.TAU_BASE,)):
            _, hw = exp.cw_hw(d, 1.0, 1.0)
            f = exp.smith_barstad(z, dx, dy, d, 1.0, hw, tf)
            base[(d, tf)] = {p: exp.bilinear(lats, lons, f, oro[p]["lat"], oro[p]["lon"]) for p in puntos}

    def p16(punto, f_ne, f_e, tau_f):
        # Redondeo a 0,01 mm/h como en el experimento y en la tabla publicada (cambia los empates del Spearman).
        return [round(exp.cw_hw(d, f_ne, f_e)[0] * base[(d, tau_f if d in exp.NIEVE_FRIA else exp.TAU_BASE)][punto], 2)
                for d in exp.DIRS]

    res_redes = {}
    for red, est in redes.items():
        filas = {}
        for k, (p, ef) in est.items():
            rel = relativa(ef, red)
            if rel:
                filas[k] = {n: exp.rho(rel, p16(p, *c)) for n, c in ci.CONFIGS.items()}
        medias = {}
        for n in ci.CONFIGS:
            v = [f[n] for f in filas.values() if f.get(n) is not None]
            medias[n] = round(sum(v) / len(v), 3) if v else None
        res_redes[red] = {"n_estaciones": len(filas), "media": medias, "rho": filas}
    res = {"estado": "EXPERIMENTAL", "rumbo": a.etiqueta,
           "generado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "sha256_sondeos": hashlib.sha256(json.dumps(sorted(sondeos.items())).encode()).hexdigest()[:16],
           "configuraciones": {n: {"f_ne": c[0], "f_e": c[1], "tau_f": c[2]} for n, c in ci.CONFIGS.items()},
           "redes": res_redes}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for red, r in res_redes.items():
        m = r["media"]
        print(f"{red:18s} n={r['n_estaciones']:2d} actual {m['actual']} prudente {m['prudente']} elegida {m['elegida']}")


if __name__ == "__main__":
    main()
