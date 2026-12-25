"""Contraste de montaña sobre nieve medida para los píxeles dudosos de VNP21. Experimental y exploratorio.

Usa las veinte pasadas ya evaluadas: no descarga nada de la NASA ni abre los originales. Las fechas y sus resultados ya
se conocían y los umbrales se eligieron viéndolos, así que describe; no confirma ni cambia el veredicto de la prueba.

Tres contrastes que no confunden nieve con suelo descubierto:
1. Dudosos frente a limpios de la misma pasada, solo en estaciones con nieve medida.
2. Nieve en fusión: con sol y aire templado su superficie está cerca de 0 °C, y nunca puede superarlos.
3. Lo mismo, separando estaciones con y sin bosque alrededor (build_lst_terrain.py).
"""
import argparse
import itertools
import json
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from statistics import fmean, median

import nasa_lst_review as review
import nasa_lst_trial as trial

# La XEMA declara centímetros, pero publica valores de hasta 3594 en alta montaña: solo son verosímiles en milímetros.
RULE = {"high_m": 1500, "snow_mm": 300, "melt_air_c": 4.0, "tolerance_c": 2.0,
        "treeless_pct": 5, "forest_pct": 25, "same_altitude_m": [2200, 2300]}
TERRAIN = trial.pilot.ROOT / "docs/datos/geo-obs/nasa-lst-terrain-20261225.json"


def snow_and_air(overpass, get=review.ask):
    """Espesor (mm) y temperatura del aire (°C) de la media hora de la pasada. Solo lecturas válidas."""
    base = overpass.replace(minute=30 if overpass.minute >= 30 else 0, second=0)
    rows = get("nzvn-apee", {"$select": "codi_estacio,codi_variable,valor_lectura,codi_estat", "$limit": 1000,
                             "$where": f"codi_variable in ('32','38') and data_lectura='{base:%Y-%m-%dT%H:%M:%S}.000'"})
    return {(x["codi_estacio"], x["codi_variable"]): float(x["valor_lectura"]) for x in rows if x.get("codi_estat") == "V"}


def from_trial(receipt, dates):
    """[(pasada, estación, altitud, clase, LST − aire)] de las doce fechas nuevas, con cielo claro en tierra."""
    if receipt["selection_sha256"] != trial.SELECTION_SHA256 or len(receipt["station_differences"]) != len(dates):
        raise ValueError("receipt does not belong to the frozen trial")
    return [(g["overpass_utc"], i, alt, kind, diff) for g, rows in zip(dates, receipt["station_differences"])
            for i, alt, clear, kind, diff in rows if clear]


def from_review(lines, granules):
    """Lo mismo para las ocho primeras fechas, desde el registro de la relectura."""
    clear = {g["overpass_utc"]: {p["id"] for p in g["stations"] if trial.is_clear(p)} for g in granules}
    out, seen = [], set()
    for line in lines:
        if line.startswith("STATIONS "):
            _, when, rows = line.split(" ", 2)
            seen.add(when)
            out += [(when, i, alt, kind, diff) for i, alt, _, kind, diff in json.loads(rows) if i in clear[when]]
    if seen != set(clear):
        raise ValueError("review log is incomplete")
    return out


def on_snow(points, get=review.ask):
    """Píxeles limpios o dudosos en estaciones altas con nieve medida; sin espesor o sin aire no se cuenta."""
    ground = {when: snow_and_air(datetime.fromisoformat(when), get) for when in sorted({p[0] for p in points})}
    out = []
    for when, i, alt, kind, diff in points:
        snow, air = ground[when].get((i, "38")), ground[when].get((i, "32"))
        if alt >= RULE["high_m"] and kind in ("CLEAN", "NEAR") and None not in (diff, snow, air) and snow >= RULE["snow_mm"]:
            out.append({"date": when[:10], "id": i, "kind": kind, "lst_c": diff+air, "air_c": air})
    return out


def reference(wfj_rows):
    """Nieve medida en Weissfluhjoch con las mismas condiciones: ¿está de verdad cerca de 0 °C?"""
    lat, lon = trial.pilot.WFJ
    values = []
    for t, v in wfj_rows:
        u = t-timedelta(hours=1, minutes=15)
        if u.month in (2, 3, 4) and u.hour in (11, 12) and None not in (v["ISWR"], v["TSS"], v["TA"]):
            low, high = trial.PROTOCOL["ground_clear"]["kt"]
            if low <= v["ISWR"]/(1361*review.solar_cosine(u, lat, lon)) <= high and v["TA"]-273.15 >= RULE["melt_air_c"]:
                values.append(v["TSS"]-273.15)
    values.sort()
    return {"n": len(values), "median_c": round(median(values), 1), "p5_c": round(values[len(values)//20], 1),
            "p95_c": round(values[int(.95*len(values))], 1),
            "within_tolerance": round(sum(abs(x) <= RULE["tolerance_c"] for x in values)/len(values), 2)}


def summary(values):
    return {"n": len(values), "median_c": round(median(values), 1), "mae_c": round(fmean(map(abs, values)), 1),
            "within_tolerance": sum(abs(x) <= RULE["tolerance_c"] for x in values), "max_c": round(max(values), 1)} if values else {"n": 0}


def by_forest(pixels, terrain):
    """Píxeles dudosos sobre nieve en fusión, con y sin bosque alrededor de la estación.

    La unidad es la estación, no el píxel: la permutación exacta reparte la etiqueta «con bosque» entre estaciones.
    """
    groups, medians = {"TREELESS": defaultdict(list), "FOREST": defaultdict(list)}, {"TREELESS": {}, "FOREST": {}}
    for p in pixels:
        if p["kind"] == "NEAR" and p["air_c"] >= RULE["melt_air_c"] and p["id"] in terrain:
            tree = terrain[p["id"]]["tree_pct"]
            if tree <= RULE["treeless_pct"] or tree >= RULE["forest_pct"]:
                groups["TREELESS" if tree <= RULE["treeless_pct"] else "FOREST"][p["id"]].append(p["lst_c"])
    for name, stations in groups.items():
        medians[name] = {i: round(median(v), 2) for i, v in sorted(stations.items())}
    low, high = RULE["same_altitude_m"]
    out = {"stations": medians, "all": {n: summary([x for v in g.values() for x in v]) for n, g in groups.items()},
           "same_altitude": {n: summary([x for i, v in g.items() if low <= terrain[i]["altitude_m"] <= high for x in v])
                             for n, g in groups.items()}, "difference_c": None, "permutation_p": None}
    values, k = {**medians["TREELESS"], **medians["FOREST"]}, len(medians["FOREST"])
    if k and len(values) > k:
        def gap(chosen):
            return fmean(values[i] for i in chosen)-fmean(v for i, v in values.items() if i not in chosen)
        seen = gap(tuple(medians["FOREST"]))
        ways = [gap(c) for c in itertools.combinations(values, k)]
        out |= {"difference_c": round(seen, 1), "permutation_p": round(sum(w >= seen-1e-9 for w in ways)/len(ways), 4)}
    return out


def analyse(pixels):
    by = defaultdict(lambda: defaultdict(list))
    for p in pixels:
        by[p["date"]][p["kind"]].append(p["lst_c"])
    shift = {d: round(median(k["NEAR"])-median(k["CLEAN"]), 1) for d, k in sorted(by.items()) if k["NEAR"] and k["CLEAN"]}
    melt = {k: [p for p in pixels if p["kind"] == k and p["air_c"] >= RULE["melt_air_c"]] for k in ("CLEAN", "NEAR")}
    dates = defaultdict(list)
    for p in melt["NEAR"]:
        dates[p["date"]].append(p["lst_c"])
    per_date = {d: round(median(v), 1) for d, v in sorted(dates.items())}
    return {"rule": RULE, "pixels": {k: sum(p["kind"] == k for p in pixels) for k in ("CLEAN", "NEAR")},
            "snow_to_snow": {"dates": shift, "mean_shift_c": round(fmean(shift.values()), 1) if shift else None,
                             "interval90_c": trial.interval(list(shift.values()))},
            "melting": {k: summary([p["lst_c"] for p in v]) for k, v in melt.items()},
            "melting_near_dates": per_date, "melting_near_interval90_c": trial.interval(list(per_date.values())),
            "above_zero": {k: sum(p["kind"] == k and p["lst_c"] > RULE["tolerance_c"] for p in pixels) for k in ("CLEAN", "NEAR")}}


def main():
    from geo_obs_wfj_positive import observations, source
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--trial", type=Path, required=True, help="recibo lst-trial.json del archivo")
    p.add_argument("--review-log", type=Path, required=True, help="líneas STATIONS de la relectura")
    p.add_argument("--wfj", required=True, help="ZIP original fijado de WFJ")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    points = from_trial(json.loads(a.trial.read_bytes()), trial.load()["selection"]["dates"])
    points += from_review(a.review_log.read_text(encoding="utf-8").splitlines(),
                          review.with_stations(json.loads(review.MANIFEST.read_bytes())["granules"]))
    pixels, terrain = on_snow(points), json.loads(TERRAIN.read_bytes())["stations"]
    result = {"schema": "nasa-lst-snow/1", "exploratory": True, "reference_wfj": reference(observations(source(a.wfj))[2]),
              **analyse(pixels), "forest": by_forest(pixels, terrain),
              "attribution": "NASA LP DAAC VNP21 v002; Meteocat, XEMA; WSL/SLF WFJ_MOD v7; ESA WorldCover 2021"}
    a.out.write_text(json.dumps(result, indent=1, ensure_ascii=False)+"\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
