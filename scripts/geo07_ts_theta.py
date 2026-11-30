#!/usr/bin/env python3
"""GEO-07 · error del proxy de temperatura estática seca (T_s) frente a la temperatura potencial (θ).

Método fijado antes de calcular nada (docs/GEO-07-TS-THETA.md, §2):
- estaciones XEMA con presión observada: Puigcerdà (YA), Das (DP), La Seu d'Urgell (CD) y Núria (DG);
- periodo: 2015-01-01 a 2025-12-31, **todas** las horas en punto con T y P válidas en las dos estaciones del par;
  no se selecciona ningún día, episodio ni régimen;
- θ = (T + 273,15)·(1000/P)^(R/c_p) y T_s = T + 273,15 + g·z/c_p, con la z de la estación;
- error del proxy en un par (a, b): e = (θ_a − θ_b) − (T_s,a − T_s,b), en K;
- salidas descriptivas: n, media, desviación típica, percentiles 5/50/95, fracciones |e| > 0,5 y > 1 K, error
  sin el sesgo constante del par, y desgloses por mes y por hora UTC; también la concordancia entre Δθ ≥ 2 K y
  ΔT_s ≥ 2 K (en ambos sentidos), que mide **el proxy frente a su referencia**, no la habilidad de nada.

No evalúa habilidad, no mira föhn ni episodios y no cambia el protocolo ni el motor.

    python scripts/geo07_ts_theta.py --cache ~/.cache/meteoportinatx/xema --out docs/datos/geo07-ts-theta
"""
import argparse
import hashlib
import json
import statistics
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

XEMA_URL = "https://analisi.transparenciacatalunya.cat/resource/nzvn-apee.json"
STATIONS = {  # código: (nombre, z en m) — mismos metadatos que scripts/geo07_coverage.py
    "YA": ("Puigcerdà", 1214), "DP": ("Das - Aeròdrom", 1096),
    "CD": ("La Seu d'Urgell - Bellestar", 849), "DG": ("Núria", 1971)}
VARS = {"32": "T", "34": "P"}
YEARS = range(2015, 2026)
G, CP, RD = 9.80665, 1004.64, 287.04
KAPPA = RD / CP
THRESHOLD_K = 2.0


def theta(t_c, p_hpa):
    return (t_c + 273.15) * (1000.0 / p_hpa) ** KAPPA


def t_static(t_c, z_m):
    return t_c + 273.15 + G * z_m / CP


def valid(t, p):
    return t is not None and p is not None and -50 <= t <= 50 and 500 <= p <= 1100


def hourly(rows):
    """{instante 'AAAA-MM-DDTHH:00': valor} solo en horas en punto con valor numérico."""
    out = {}
    for r in rows:
        ts = r.get("data_lectura", "")
        if ts[14:16] != "00":
            continue
        try:
            out[ts[:16]] = float(r["valor_lectura"])
        except (KeyError, TypeError, ValueError):
            continue
    return out


def pair_errors(sa, sb, za, zb):
    """sa/sb: {instante: (T, P)}. Devuelve [(instante, e, Δθ, ΔT_s)]."""
    out = []
    for k in sorted(set(sa) & set(sb)):
        (ta, pa), (tb, pb) = sa[k], sb[k]
        if not (valid(ta, pa) and valid(tb, pb)):
            continue
        dth = theta(ta, pa) - theta(tb, pb)
        dts = t_static(ta, za) - t_static(tb, zb)
        out.append((k, dth - dts, dth, dts))
    return out


def _pct(v, q):
    v = sorted(v)
    a = (len(v) - 1) * q
    i, j = int(a), min(int(a) + 1, len(v) - 1)
    return v[i] * (1 - (a - i)) + v[j] * (a - i)


def describe(errs):
    e = [x[1] for x in errs]
    if not e:
        return {"n": 0}
    med = statistics.median(e)
    anom = [x - med for x in e]
    agree = {"dth_ge": 0, "dts_ge": 0, "ambos": 0}
    for _, _, dth, dts in errs:
        for sign in (1, -1):
            a, b = sign * dth >= THRESHOLD_K, sign * dts >= THRESHOLD_K
            agree["dth_ge"] += a
            agree["dts_ge"] += b
            agree["ambos"] += a and b
    r = lambda x: round(x, 3)
    return {"n": len(e), "media_K": r(statistics.fmean(e)), "sd_K": r(statistics.pstdev(e)),
            "p05_K": r(_pct(e, .05)), "p50_K": r(med), "p95_K": r(_pct(e, .95)),
            "frac_abs_gt_0_5": r(sum(abs(x) > .5 for x in e) / len(e)),
            "frac_abs_gt_1": r(sum(abs(x) > 1 for x in e) / len(e)),
            "sd_sin_sesgo_K": r(statistics.pstdev(anom)),
            "p95_abs_sin_sesgo_K": r(_pct([abs(x) for x in anom], .95)),
            "umbral_2K_dtheta": agree["dth_ge"], "umbral_2K_dts": agree["dts_ge"], "umbral_2K_ambos": agree["ambos"]}


def fetch(code, var, year, cache):
    f = Path(cache) / f"{code}_{var}_{year}.json"
    if f.is_file():
        return f
    q = {"$select": "data_lectura,valor_lectura", "$order": "data_lectura", "$limit": "60000",
         "$where": (f"codi_estacio='{code}' AND codi_variable='{var}' AND data_lectura >= '{year}-01-01T00:00:00'"
                    f" AND data_lectura < '{year + 1}-01-01T00:00:00'")}
    for attempt in range(4):                          # el portal corta conexiones de vez en cuando
        try:
            with urllib.request.urlopen(XEMA_URL + "?" + urllib.parse.urlencode(q), timeout=300) as resp:
                data = resp.read()
            break
        except OSError:
            if attempt == 3:
                raise
            time.sleep(10 * (attempt + 1))
    json.loads(data)                                  # falla antes de guardar si no es JSON
    tmp = f.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.rename(f)
    return f


def load(cache):
    series, sha = {}, hashlib.sha256()
    for code in STATIONS:
        t, p = {}, {}
        for year in YEARS:
            for var, name in VARS.items():
                f = Path(cache) / f"{code}_{var}_{year}.json"
                raw = f.read_bytes()
                sha.update(f.name.encode() + raw)
                (t if name == "T" else p).update(hourly(json.loads(raw)))
        series[code] = {k: (t[k], p[k]) for k in t.keys() & p.keys()}
    return series, sha.hexdigest()


def analyse(series):
    res = {"pares": {}, "mensual": [], "horario": []}
    for a, b in combinations(STATIONS, 2):
        errs = pair_errors(series[a], series[b], STATIONS[a][1], STATIONS[b][1])
        key = f"{a}-{b}"
        res["pares"][key] = describe(errs)
        for m in range(1, 13):
            sub = [x for x in errs if int(x[0][5:7]) == m]
            res["mensual"].append({"par": key, "mes": m, **describe(sub)})
        for h in range(24):
            sub = [x for x in errs if int(x[0][11:13]) == h]
            res["horario"].append({"par": key, "hora_utc": h, **describe(sub)})
    return res


def write(out, res, meta):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cols = ["n", "media_K", "sd_K", "p05_K", "p50_K", "p95_K", "frac_abs_gt_0_5", "frac_abs_gt_1",
            "sd_sin_sesgo_K", "p95_abs_sin_sesgo_K", "umbral_2K_dtheta", "umbral_2K_dts", "umbral_2K_ambos"]
    with open(out / "resumen.csv", "w", encoding="utf-8") as f:
        f.write("par;" + ";".join(cols) + "\n")
        for k, d in res["pares"].items():
            f.write(k + ";" + ";".join(str(d.get(c, "")) for c in cols) + "\n")
    for name, key in (("mensual.csv", "mes"), ("horario.csv", "hora_utc")):
        with open(out / name, "w", encoding="utf-8") as f:
            f.write(f"par;{key};" + ";".join(cols) + "\n")
            for d in res["mensual" if key == "mes" else "horario"]:
                f.write(f"{d['par']};{d[key]};" + ";".join(str(d.get(c, "")) for c in cols) + "\n")
    (out / "metadatos.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", type=Path, required=True, help="directorio fuera del repositorio")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    a.cache.mkdir(parents=True, exist_ok=True)
    jobs = [(c, v, y) for c in STATIONS for v in VARS for y in YEARS]
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        list(pool.map(lambda j: fetch(*j, a.cache), jobs))
    series, sha = load(a.cache)
    res = analyse(series)
    meta = {"metodo": "docs/GEO-07-TS-THETA.md §2 (fijado antes de calcular)", "fuente": XEMA_URL,
            "atribucion": "Meteocat XEMA (Servei Meteorològic de Catalunya), dades obertes de la Generalitat de Catalunya",
            "estaciones": {k: {"nombre": n, "z_m": z} for k, (n, z) in STATIONS.items()},
            "periodo": f"{YEARS.start}-01-01/{YEARS.stop - 1}-12-31", "muestreo": "horas en punto (minuto 00)",
            "constantes": {"g": G, "cp": CP, "Rd": RD}, "sha256_origen": sha,
            "horas_validas_por_estacion": {k: len(v) for k, v in series.items()},
            "nota": "Descriptivo; no es una evaluación de habilidad ni selecciona episodios."}
    write(a.out, res, meta)
    print(json.dumps(res["pares"], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
