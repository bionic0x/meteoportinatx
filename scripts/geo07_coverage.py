#!/usr/bin/env python3
"""GEO-07, fase 07-2a: auditoría de cobertura horaria y universo de días elegibles por par de estaciones.

Solo cuenta horas con dato; **no lee ni guarda ningún valor meteorológico** (ver geo07_coverage_core). Uso:

    python scripts/geo07_coverage.py --mf-dir DIR [--out docs/datos/geo07-cobertura] [--sin-xema]

DIR contiene los ficheros horarios de Météo-France (Licence Ouverte 2.0):
    https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/HOR/H_{09,66}_{2010-2019,previous-2020-2024,latest-2025-2026}.csv.gz
La XEMA (Meteocat, datos abiertos de la Generalitat) se consulta con conteos agregados por día (Socrata, sin clave).
Los pares son CANDIDATOS por rol físico (§5 del protocolo), no una selección: la lista definitiva se fija al congelar.
"""
import argparse
import csv
import gzip
import hashlib
import json
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import geo07_coverage_core as c  # noqa: E402

START, END = date(2015, 1, 1), date(2025, 12, 31)          # periodo candidato (§12), condicionado a esta auditoría
BOX = (42.2, 43.0, 1.3, 2.7)                               # lat_s, lat_n, lon_w, lon_e
MF_VARS = {"T": "T", "U": "HR", "PSTAT": "P", "RR1": "precip", "FF": "viento"}
XEMA_URL = "https://analisi.transparenciacatalunya.cat/resource/nzvn-apee.json"
XEMA_STATIONS = {   # mismas estaciones que src/pirineo.py (XEMA_STATIONS)
    "YA": ("Puigcerdà", 42.44013, 1.93482, 1214), "DP": ("Das - Aeròdrom", 42.38603, 1.86639, 1096),
    "Z3": ("Malniu", 42.46605, 1.77850, 2229), "ZD": ("La Tosa d'Alp", 42.32213, 1.89716, 2478),
    "Z9": ("Cadí Nord", 42.29265, 1.71498, 2145), "DG": ("Núria", 42.39848, 2.15517, 1971),
    "ZC": ("Ulldeter", 42.42102, 2.24593, 2413), "CD": ("La Seu d'Urgell - Bellestar", 42.37083, 1.43279, 849)}
XEMA_VARS = {"T": ["32"], "HR": ["33"], "P": ["34"], "precip": ["35"], "viento": ["30", "46"]}

FOEHN, PREC, WIND = ["T", "HR", "P"], ["precip"], ["viento"]
# Rol físico → (estaciones candidatas a barlovento, a sotavento, variables). Identificador = "fuente:id".
ROLES = {
    "foehn_norte_puymorens": (["MF:66147402", "MF:09139400", "MF:09024004"], ["XEMA:YA", "XEMA:DP", "MF:66202001"], FOEHN),
    "foehn_norte_envalira": ([], [], FOEHN),                     # sin estaciones de Andorra: UNKNOWN
    "foehn_sur_ariege": (["XEMA:YA", "XEMA:DP", "MF:66202001"], ["MF:09024004", "MF:09328001", "MF:09099001", "MF:09023002"], FOEHN),
    "realce_n_no": (["MF:09024004", "MF:09139400", "MF:66147402"], ["XEMA:YA", "XEMA:DP", "MF:66202001"], PREC),
    "realce_e_se": (["MF:66204400", "XEMA:DG", "XEMA:ZC", "MF:66194002"], ["MF:09024004", "MF:09099001", "MF:09328001"], PREC),
    "canalizacion_segre": (["XEMA:Z3", "MF:66147402"], ["XEMA:DP", "XEMA:CD"], WIND),
}


def read_mf(paths):
    """{(id): meta}, {id: {var: {date: horas}}} contando solo celdas no vacías, en el periodo y la caja."""
    meta, counts = {}, defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    for path in paths:
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            r = csv.reader(f, delimiter=";")
            head = next(r)
            ix = {k: i for i, k in enumerate(head)}
            cols = [(ix[k], v) for k, v in MF_VARS.items() if k in ix]
            for row in r:
                ts = row[ix["AAAAMMJJHH"]]
                d = date(int(ts[:4]), int(ts[4:6]), int(ts[6:8]))
                if not START <= d <= END:
                    continue
                lat, lon = float(row[ix["LAT"]]), float(row[ix["LON"]])
                if not (BOX[0] <= lat <= BOX[1] and BOX[2] <= lon <= BOX[3]):
                    continue
                sid = row[ix["NUM_POSTE"]]
                meta.setdefault(sid, {"nombre": row[ix["NOM_USUEL"]].strip(), "lat": lat, "lon": lon,
                                      "alt": int(float(row[ix["ALTI"]] or 0))})
                for i, var in cols:
                    if i < len(row) and row[i].strip():
                        counts[sid][var][d] += 1
    daily = {sid: {v: {d: c.day_fraction(n, 24) for d, n in dd.items()} for v, dd in vars_.items()}
             for sid, vars_ in counts.items()}
    return meta, daily


def _xema_query(code, varcode, year, tries=3):
    for k in range(tries):
        try:
            return _xema_query_once(code, varcode, year)
        except OSError:
            if k == tries - 1:
                raise
    raise RuntimeError("inalcanzable")


def _xema_query_once(code, varcode, year):
    q = {"$select": "date_trunc_ymd(data_lectura) as d,count(*) as n",
         "$where": (f"codi_estacio='{code}' AND codi_variable='{varcode}' AND data_lectura >= '{year}-01-01T00:00:00'"
                    f" AND data_lectura < '{year + 1}-01-01T00:00:00'"),
         "$group": "d", "$limit": "1000"}
    with urllib.request.urlopen(XEMA_URL + "?" + urllib.parse.urlencode(q), timeout=120) as resp:
        return code, varcode, json.load(resp)


def read_xema():
    """{code: {var: {date: fracción}}} con conteos semihorarios (48 por día). Viento = máximo de v10 y v2."""
    jobs = [(code, vc, y) for code in XEMA_STATIONS for vcs in XEMA_VARS.values() for vc in vcs
            for y in range(START.year, END.year + 1)]
    inv = {vc: v for v, vcs in XEMA_VARS.items() for vc in vcs}
    daily = defaultdict(lambda: defaultdict(dict))
    errors = []
    with ThreadPoolExecutor(6) as ex:
        futs = [ex.submit(_xema_query, *j) for j in jobs]
        for job, fut in zip(jobs, futs):
            try:
                code, vc, rows = fut.result()
            except Exception as exc:  # noqa: BLE001 — se registra; el hueco queda como UNKNOWN, nunca como cero
                errors.append(f"{job}: {type(exc).__name__}")
                continue
            var = inv[vc]
            for r in rows:
                d = date.fromisoformat(r["d"][:10])
                f = c.day_fraction(int(r["n"]), 48)
                daily[code][var][d] = max(daily[code][var].get(d, 0.0), f)
    return daily, errors


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--mf-dir", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=Path("docs/datos/geo07-cobertura"))
    ap.add_argument("--sin-xema", action="store_true")
    ap.add_argument("--cache-xema", type=Path, help="JSON con los conteos diarios de la XEMA (se crea si no existe)")
    a = ap.parse_args(argv)
    paths = sorted(a.mf_dir.glob("H_*.csv.gz"))
    mf_meta, mf_daily = read_mf(paths)
    if a.sin_xema:
        xema_daily, xema_errors = {}, ["no consultada (--sin-xema)"]
    elif a.cache_xema and a.cache_xema.exists():
        raw = json.loads(a.cache_xema.read_text())
        xema_daily = {k: {v: {date.fromisoformat(d): f for d, f in dd.items()} for v, dd in vs.items()}
                      for k, vs in raw["daily"].items()}
        xema_errors = raw["errors"]
    else:
        xema_daily, xema_errors = read_xema()
        if a.cache_xema:
            a.cache_xema.write_text(json.dumps({"errors": xema_errors, "daily": {k: {v: {d.isoformat(): f for d, f in dd.items()}
                                    for v, dd in vs.items()} for k, vs in xema_daily.items()}}))

    stations = {f"MF:{k}": dict(v, fuente="Météo-France", id=k) for k, v in mf_meta.items()}
    for k, (n, la, lo, alt) in XEMA_STATIONS.items():
        stations[f"XEMA:{k}"] = {"fuente": "Meteocat XEMA", "id": k, "nombre": n, "lat": la, "lon": lo, "alt": alt}
    daily = {f"MF:{k}": v for k, v in mf_daily.items()}
    daily.update({f"XEMA:{k}": v for k, v in xema_daily.items()})
    candidates = sorted({s for b, s_, _ in ROLES.values() for s in b + s_})

    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "estaciones.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["clave", "fuente", "id", "nombre", "lat", "lon", "alt_m", "candidata_rol"])
        for k in sorted(stations):
            s = stations[k]
            w.writerow([k, s["fuente"], s["id"], s["nombre"], s["lat"], s["lon"], s["alt"], int(k in candidates)])

    summary = {}
    with open(a.out / "resumen.csv", "w", newline="", encoding="utf-8") as f, \
         open(a.out / "mensual_candidatas.csv", "w", newline="", encoding="utf-8") as g:
        w, wm = csv.writer(f), csv.writer(g)
        w.writerow(["clave", "variable", "meses", "meses_con_dato", "frac_meses_ge80", "completitud_media",
                    "primer_mes", "ultimo_mes", "cumple_criterio_propuesto"])
        wm.writerow(["clave", "variable", "mes", "completitud"])
        for k in sorted(stations):
            for var in ["T", "HR", "P", "precip", "viento"]:
                dd = daily.get(k, {}).get(var, {})
                monthly = c.monthly_completeness(dd, START, END)
                ok, frac = c.criterion(monthly)
                with_data = [ym for ym, v in monthly.items() if v > 0]
                summary[(k, var)] = ok
                w.writerow([k, var, len(monthly), len(with_data), f"{frac:.3f}",
                            f"{sum(monthly.values()) / len(monthly):.3f}",
                            "%04d-%02d" % with_data[0] if with_data else "", "%04d-%02d" % with_data[-1] if with_data else "",
                            int(ok)])
                if k in candidates:
                    for (y, m), v in monthly.items():
                        wm.writerow([k, var, "%04d-%02d" % (y, m), f"{v:.3f}"])

    with open(a.out / "universo_pares.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rol", "barlovento", "sotavento", "variables", "ambas_cumplen_criterio", "anio",
                    "dias_elegibles", "dias"])
        for rol, (bar, sot, vars_) in ROLES.items():
            if not bar or not sot:
                w.writerow([rol, "", "", "+".join(vars_), "UNKNOWN", "", "", ""])
                continue
            # Föhn: además, variante sin presión (θ no calculable en la estación; ver GEO-07-COBERTURA.md).
            for vs in ([vars_, ["T", "HR"]] if vars_ == FOEHN else [vars_]):
                for x in bar:
                    for y in sot:
                        if x == y:
                            continue
                        both = all(summary.get((s, v), False) for s in (x, y) for v in vs)
                        uni = c.pair_universe(daily.get(x, {}), daily.get(y, {}), vs, START, END)
                        for anio, (e, n) in sorted(uni.items()):
                            w.writerow([rol, x, y, "+".join(vs), int(both), anio, e, n])

    meta = {"generado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "periodo": [START.isoformat(), END.isoformat()], "caja": BOX,
            "criterio_propuesto": {"completitud_mensual_min": c.MONTH_THRESHOLD, "fraccion_meses_min": c.MONTH_SHARE,
                                   "dia_utilizable_min": round(c.MIN_DAY_FRACTION, 4)},
            "fuentes": {"Météo-France HOR": {"licencia": "Licence Ouverte 2.0 (Etalab)",
                                             "ficheros": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}},
                        "Meteocat XEMA": {"licencia": "Datos abiertos de la Generalitat de Catalunya", "url": XEMA_URL,
                                          "errores": xema_errors}},
            "aviso": "Solo disponibilidad de datos. No contiene valores meteorológicos ni firmas. Pares candidatos, no seleccionados."}
    (a.out / "metadatos.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(stations)} estaciones; {len(candidates)} candidatas; errores XEMA: {len(xema_errors)}")


if __name__ == "__main__":
    main()
