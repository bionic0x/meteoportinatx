"""Días despejados a la vez en Weissfluhjoch y en el Pirineo, con radiación medida en tierra.

Ordena candidatos para el piloto de superficie sin consultar nada del satélite: ni valores, ni QA, ni nubes.
Entradas: el original fijado de WFJ y la irradiancia (variable 36) de tres estaciones altas de la XEMA.
"""
import argparse
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

XEMA = "https://analisi.transparenciacatalunya.cat/resource/nzvn-apee.json"
STATIONS = {"Z3": "Malniu", "Z9": "Cadí Nord", "ZC": "Ulldeter"}
YEARS = range(2012, 2018)
HALF = timedelta(minutes=30)
RULE = {
    "clear_sky": "percentil 97 de la misma media hora en ±7 días de 2012-2017, por punto",
    "transparency": "irradiancia / cielo despejado",
    "LST": "mínimo de las medias horas de 11:00 a 13:30 UTC en los cuatro puntos; febrero a abril; mejor día de cada año",
    "ALBEDO": ("días de la ventana de 16 (8 antes a 7 después) con transparencia mínima >= 0,85: el menor entre WFJ y Pirineo, "
               "luego la suma, luego la fecha más temprana; nominal del 15 de febrero al 20 de abril; mejor ventana de cada año"),
    "clear_day": .85, "order": "años por puntuación, los cuatro primeros con granule que cumpla la regla de catálogo"}


def season(year):
    return [datetime(year, 1, 20)+timedelta(days=i) for i in range(110)]


def reading_ids(station, year):
    """Los identificadores del proveedor llevan estación, variable y hora: pedirlos exactos evita consultas lentas."""
    return [f"{station}36{t:%d%m%y%H%M}" for d in season(year) for t in (d+timedelta(hours=10)+HALF*k for k in range(10))]


def fetch(ids):
    query = urlencode({"$select": "id,codi_estacio,codi_variable,data_lectura,valor_lectura,codi_estat", "$limit": 1000,
                       "$where": "id in ("+",".join(f"'{i}'" for i in ids)+")"})
    request = Request(XEMA+"?"+query, headers={"User-Agent": "MeteoPortinatx research, bounded public access"})
    with urlopen(request, timeout=60) as response:
        return json.loads(response.read(2_000_000))


def download(get=fetch):
    parts = [ids[k:k+150] for s in STATIONS for y in YEARS for ids in [reading_ids(s, y)] for k in range(0, len(ids), 150)]
    with ThreadPoolExecutor(3) as pool:
        return sorted((x for part in pool.map(get, parts) for x in part), key=lambda x: x["id"])


def series(readings, wfj):
    """{punto: {hora UTC: W/m2}}. XEMA etiqueta el inicio del intervalo; WFJ está en UTC+1. Solo lecturas válidas."""
    out = defaultdict(dict)
    for x in readings:
        if x["codi_variable"] != "36" or x["codi_estacio"] not in STATIONS:
            raise ValueError("unexpected reading")
        if x.get("codi_estat") == "V":
            out[x["codi_estacio"]][datetime.fromisoformat(x["data_lectura"][:19])] = float(x["valor_lectura"])
    for t, v in wfj:
        t -= timedelta(hours=1)
        if v["ISWR"] is not None and t.year in YEARS:
            out["WFJ"][t] = v["ISWR"]
    return out


def transparency(values):
    """Cociente con el percentil 97 estacional de cada media hora."""
    pools = defaultdict(list)
    for t, g in values.items():
        pools[t.timetuple().tm_yday, t.hour, t.minute].append(g)
    top = {}
    for day, h, m in pools:
        pool = sorted(g for k in range(day-7, day+8) for g in pools.get((k, h, m), ()))
        top[day, h, m] = pool[int(.97*(len(pool)-1))]
    return {t: g/top[t.timetuple().tm_yday, t.hour, t.minute] for t, g in values.items()
            if top[t.timetuple().tm_yday, t.hour, t.minute] > 0}


def daily(ratios):
    """Mínimo de mediodía por día: (WFJ, peor de las tres del Pirineo). Un hueco deja el día sin puntuación."""
    out = {}
    for d in (d for y in YEARS for d in season(y)):
        slots = [d+timedelta(hours=11)+HALF*k for k in range(6)]
        worst = {s: min((ratios[s].get(t, -1) for t in slots)) for s in ("WFJ", *STATIONS)}
        if min(worst.values()) >= 0:
            out[d] = (worst["WFJ"], min(worst[s] for s in STATIONS))
    return out


def rank(days):
    """Candidatos por año, de mejor a peor."""
    lst, albedo = defaultdict(list), defaultdict(list)
    for d, pair in days.items():
        if 2 <= d.month <= 4:
            lst[d.year].append((round(min(pair), 4), d))
        window = [d+timedelta(days=k) for k in range(-8, 8)]
        if datetime(d.year, 2, 15) <= d <= datetime(d.year, 4, 20) and all(x in days for x in window):
            clear = [sum(days[x][i] >= RULE["clear_day"] for x in window) for i in (0, 1)]
            albedo[d.year].append((min(clear), sum(clear), d))
    return {"LST": {y: [{"date": f"{d:%Y-%m-%d}", "score": q} for q, d in sorted(v, key=lambda x: (-x[0], x[1]))] for y, v in lst.items()},
            "ALBEDO": {y: [{"date": f"{d:%Y-%m-%d}", "clear_days_min": a, "clear_days_sum": b}
                           for a, b, d in sorted(v, key=lambda x: (-x[0], -x[1], x[2]))] for y, v in albedo.items()}}


def main():
    from geo_obs_spatial_operator import canonical, sha
    from geo_obs_wfj_positive import observations, source
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--wfj", required=True, help="ZIP original fijado de WFJ")
    p.add_argument("--readings", type=Path, help="lecturas XEMA ya descargadas; si no, se descargan")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    raw = source(a.wfj)
    readings = json.loads(a.readings.read_bytes()) if a.readings else download()
    days = daily({k: transparency(v) for k, v in series(readings, observations(raw)[2]).items()})
    ranked = rank(days)
    out = {"schema": "nasa-surface-dates/1", "rule": RULE, "stations": STATIONS, "wfj_sha256": sha(raw),
           "readings": len(readings), "readings_sha256": sha(canonical(sorted(readings, key=lambda x: x["id"]))),
           "candidates": {s: {str(y): v[:8] for y, v in sorted(t.items())} for s, t in ranked.items()},
           "first_selection": {f"{y}-02-01": [round(x, 2) for x in days[datetime(y, 2, 1)]] for y in range(2014, 2018)},
           "attribution": "WSL/SLF WFJ_MOD v7, DOI 10.16904/1.7 (ODbL/DbCL); Meteocat, XEMA"}
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write("\n")
    for s, t in out["candidates"].items():
        print(s, {y: [tuple(x.values()) for x in v[:3]] for y, v in t.items()})
    print("primera selección (WFJ, Pirineo):", out["first_selection"])


if __name__ == "__main__":
    main()
