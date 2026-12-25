"""Estudio sin red: ¿cuántos perfiles, y dónde, hacen falta para dar la cota de nieve en todo el mapa?

Lee la salida de `cota_malla_sonda.py` y usa `profile_diag` del motor tal cual: compara dónde se pide la columna, no fórmulas
nuevas. El contraste es con el bulbo húmedo (Tw) medido en estaciones de Meteocat; la cota en sí no se ha observado. EXPERIMENTAL.
"""
import argparse
import gzip
import hashlib
import json
import math
import random
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import pirineo  # noqa: E402

GROUND = {"norte": 2282, "sur": 1088, "aran": 2117, "pallars": 2633}      # `superficie_m` publicada por el motor el 24-12-2026
STATION_PROFILE = {**dict.fromkeys("CD DP YA Z9 Z3 ZD DG ZC UI MS WV M6 ZB".split(), "sur"),
                   **dict.fromkeys("XH YG CT Z7 Z2 Z5 YT".split(), "pallars"), **dict.fromkeys("YN Z6 Z1 VS".split(), "aran")}
LOW_M = 1400                                                               # una columna «baja» arranca aquí o más abajo
CELLS = [(42.3 + .05 * i, .45 + .05 * j) for i in range(11) for j in range(36)]   # caja de la malla publicada
WET_MM = .1
EXTENSIONS_M = (150, 250)                                                  # prolongaciones bajo la superficie del modelo que se prueban
CONTROL_M = 1200                                                           # control: las cuatro columnas de hoy, llevadas hasta aquí
NORTH = {(42.7, 1.8), (42.8, .7), (42.8, 1.3), (42.8, 1.5), (42.8, 2.1)}   # nodos elegidos al norte de la divisoria
MOVED = {"norte": (42.7, 1.8), "aran": (42.8, .7), "pallars": (42.5, 1.2)}  # opción mínima: elegidas a mano entre las seis; el sur no se toca
REGION = {"norte": lambda n: n[0] >= 42.7 and n[1] >= 1.4, "aran": lambda n: n[0] >= 42.7 and n[1] <= 1.0,     # nodos bajos que podrían sustituirlas
          "pallars": lambda n: n[0] <= 42.6 and n[1] <= 1.3}
EPISODE_GAP_H = 24
RESAMPLES = 2000


def km(a, b):
    return math.hypot((a[0] - b[0]) * 111.2, (a[1] - b[1]) * 82)


def diag(row):
    empty = [None] * len(row["hourly"]["time"])              # el viento no interviene en la cota y no se pidió
    wind = {f"wind_{v}_{p}hPa": empty for v in ("speed", "direction") for p in pirineo.LEVELS}
    return pirineo.profile_diag({**wind, **row["hourly"], "_elevation": row["superficie_m"]})


def column_tw(row):
    """Nodos (altura, Tw) de cada hora con la misma regla que `profile_diag`: fuera los niveles bajo la superficie."""
    h, zs, out = row["hourly"], row["superficie_m"], []
    for k in range(len(h["time"])):
        nodes = []
        for p in pirineo.LEVELS:
            t, rh, z = (h[f"{v}_{p}hPa"][k] for v in ("temperature", "relative_humidity", "geopotential_height"))
            if None not in (t, rh, z) and z > zs + 10:
                nodes.append({"z": z, "Tw": pirineo.pd.wet_bulb(t, pirineo.pd._dewpoint(t, rh), p)})
        t, d, sp = (h[v][k] for v in ("temperature_2m", "dew_point_2m", "surface_pressure"))
        if None not in (t, d, sp):
            nodes.append({"z": zs, "Tw": pirineo.pd.wet_bulb(t, d, sp)})
        out.append(sorted(nodes, key=lambda n: n["z"]))
    return out


def moved(row, ground):
    """La columna con los 2 m llevados a otra altitud, como hace Open-Meteo si no se pide `elevation=nan`.

    APROXIMADO: 6,5 °C/km con la misma humedad relativa y presión hidrostática. No es su código."""
    h, dz, t2, td, sp = row["hourly"], ground - row["superficie_m"], [], [], []
    for t, d, p in zip(h["temperature_2m"], h["dew_point_2m"], h["surface_pressure"]):
        if None in (t, d, p):
            t2.append(None), td.append(None), sp.append(None)
            continue
        new = t - .0065 * dz
        g = math.log(max(pirineo.fase.rh_desde_td(t, d), 1) / 100) + 17.62 * new / (243.12 + new)
        t2.append(new), td.append(243.12 * g / (17.62 - g)), sp.append(p * math.exp(-dz / (29.27 * (273.15 + (t + new) / 2))))
    return {**row, "superficie_m": ground, "hourly": {**h, "temperature_2m": t2, "dew_point_2m": td, "surface_pressure": sp}}


def known(hour, altitude):
    """`sobre_cota_copo` del motor: None = no se puede decir a qué lado de la cota está el punto."""
    level = hour["cota_copo_m"]
    if level is None:
        return None
    return True if altitude >= level else None if hour["cota_estado"] == "CENSURADA_SUPERFICIE" else False


def affirmable(hour, altitude):
    """¿Se puede afirmar lluvia o nieve? Además de la cota, el motor no debe dudar del hielo de la nube (regla de «Hoy»)."""
    return known(hour, altitude) is not None and hour["cota_condicion"] != "GLACIACION_DUDOSA"


def lowest(options):
    """La divisoria usa, en cada hora, el perfil de cota más baja, como `point_snow_levels`."""
    return min(options, key=lambda h: h["cota_copo_m"] if h["cota_copo_m"] is not None else 1e9)


def episodes(wet):
    """Bloques de horas con precipitación separados por al menos un día seco: la unidad que se remuestrea."""
    groups = []
    for hour in sorted(wet):
        if groups and hour - groups[-1][-1] < EPISODE_GAP_H:
            groups[-1].append(hour)
        else:
            groups.append([hour])
    return groups


def interval(groups, statistic):
    """IC del 95 % remuestreando episodios enteros. Con tan pocos es orientativo."""
    rng, values = random.Random(144), []
    for _ in range(RESAMPLES):
        value = statistic([h for _ in groups for h in rng.choice(groups)])
        if value is not None:
            values.append(value)
    values.sort()
    return [round(values[int(q * (len(values) - 1))], 2) for q in (.025, .975)]


def profiles_of(poi):
    ident, zone = poi[0], poi[5]
    side = pirineo.VERTIENTE_PUNTO.get(ident) or pirineo.VERTIENTE_ZONA.get(zone)
    return (pirineo.PERFIL_ZONA[zone],) if zone in pirineo.PERFIL_ZONA else ("norte", "sur") if side == "divisoria" else (side,)


def spread(candidates, count):
    """Elige por geometría, sin mirar aciertos: cada columna nueva es la que más acerca el mapa a una columna."""
    chosen = []
    while len(chosen) < count:
        chosen.append(min((n for n in candidates if n not in chosen), key=lambda n: sum(min(km(m, c) for m in chosen + [n]) ** 2 for c in CELLS)))
    return chosen


def closest(nodes, place):
    return min(nodes, key=lambda n: km(n, place))


def errors(values):
    values = list(values)
    if not values:
        return {"n": 0}
    return {"n": len(values), "sesgo_c": round(st.mean(values), 2), "eam_c": round(st.mean(map(abs, values)), 2)}


def split(pairs):
    pairs = list(pairs)
    return {"todas": errors(e for e, _ in pairs), "con_precipitacion": errors(e for e, w in pairs if w)}


def study(data):
    rows = {tuple(c["nodo"]): c for c in data["columnas"]}
    nodes, surface = list(rows), {n: c["superficie_m"] for n, c in rows.items()}
    times = rows[nodes[0]]["hourly"]["time"]
    index, stations = {t: i for i, t in enumerate(times)}, data["xema"]["estaciones"]
    readings, observed = {}, {}
    for code, when, name, value in data["xema"]["lecturas"]:
        readings.setdefault((code, when), {})[name] = value
    for (code, when), r in readings.items():
        if len(r) == 2 and when in index:
            pressure = 1013.25 * (1 - 2.25577e-5 * stations[code][3]) ** 5.25588
            observed[code, index[when]] = pirineo.pd.wet_bulb(r["T"], pirineo.pd._dewpoint(r["T"], max(1, r["HR"])), pressure)
    wet = {n: [(v or 0) >= WET_MM for v in rows[n]["hourly"]["precipitation"]] for n in nodes}
    home = {k: closest(nodes, v) for k, v in pirineo.PROFILE_POINTS.items()}
    today = {k: moved(rows[n], GROUND[k]) for k, n in home.items()}
    pois, low = pirineo.POIS, [n for n in nodes if surface[n] <= LOW_M]
    base = {c: (c_[1], c_[2]) for c, c_ in stations.items()}

    sides = {p[0]: {"norte", "sur"} if len(profiles_of(p)) == 2 else {"norte"} if profiles_of(p)[0] in ("norte", "aran") else {"sur"} for p in pois}

    def table(columns):
        """Series por punto. Cada punto usa la columna más cercana de su vertiente; la divisoria, la de cota más baja de las dos."""
        diags = {n: diag(c) for n, c in columns.items()}
        out = {}
        for p in pois:
            own = [closest([n for n in columns if (n in NORTH) == (side == "norte")], p[2:4]) for side in sorted(sides[p[0]])]
            out[p[0]] = [lowest([diags[n][i] for n in own]) for i in range(len(times))]
        return out

    def engine_table(columns):
        diags = {k: diag(c) for k, c in columns.items()}
        return {p[0]: [lowest([diags[k][i] for k in profiles_of(p)]) for i in range(len(times))] for p in pois}

    def near(code, columns):
        side = STATION_PROFILE[code] == "aran"
        return closest([n for n in columns if (n in NORTH) == side], base[code])

    poi_wet = {p[0]: wet[closest(nodes, p[2:4])] for p in pois}

    def coverage(series, only=None):
        flags = [(known(h, p[6]) is not None, affirmable(h, p[6]), w) for p in pois if only is None or p[0] in only for h, w in zip(series[p[0]], poi_wet[p[0]])]
        rate = lambda k, rows: round(100 * st.mean(f[k] for f in rows), 1)
        rainy = [f for f in flags if f[2]]
        return {"fase_afirmable_con_precipitacion_pct": rate(1, rainy), "cota_conocida_con_precipitacion_pct": rate(0, rainy), "cota_conocida_todas_pct": rate(0, flags)}

    def differences(pick):
        """Error de Tw por estación alta y hora."""
        out = {}
        for (code, i), obs in observed.items():
            if stations[code][3] > 1500:
                model = pirineo.fase.lerp(pick(code)[i], stations[code][3], "Tw")
                if model is not None:
                    out[code, i] = model - obs
        return out

    station_wet = {code: wet[closest(nodes, base[code])] for code in stations}
    asked = sum(stations[code][3] > 1500 for code, _ in observed)

    def contrast(diffs, common=None):
        rows_ = [(e, station_wet[c][i]) for (c, i), e in diffs.items() if common is None or (c, i) in common]
        return {**split(rows_), "horas_con_dato_pct": round(100 * len(rows_) / asked, 1)}

    chosen = spread(low, 6)
    real = {n: rows[n] for n in chosen}
    series = {"hoy": engine_table(today), "hoy_superficie_real": engine_table({k: rows[n] for k, n in home.items()}),
              "hoy_a_1200_m": engine_table({k: moved(rows[n], min(CONTROL_M, surface[n])) for k, n in home.items()}), "seis": table(real)}
    today_tw = {k: column_tw(c) for k, c in today.items()}
    control_tw = {k: column_tw(moved(rows[n], min(CONTROL_M, surface[n]))) for k, n in home.items()}
    real_tw, home_tw = {n: column_tw(c) for n, c in real.items()}, {k: column_tw(rows[n]) for k, n in home.items()}
    diffs = {"hoy": differences(lambda c: today_tw[STATION_PROFILE[c]]), "hoy_superficie_real": differences(lambda c: home_tw[STATION_PROFILE[c]]),
             "hoy_a_1200_m": differences(lambda c: control_tw[STATION_PROFILE[c]]), "seis": differences(lambda c: real_tw[near(c, real)])}
    for meters in EXTENSIONS_M:
        longer = {n: moved(rows[n], surface[n] - meters) for n in chosen}
        longer_tw = {n: column_tw(c) for n, c in longer.items()}
        series[f"seis_mas_{meters}_m"], diffs[f"seis_mas_{meters}_m"] = table(longer), differences(lambda c, t=longer_tw: t[near(c, real)])
    for name, meters in (("tres_recolocadas", 0), (f"tres_recolocadas_mas_{EXTENSIONS_M[0]}_m", EXTENSIONS_M[0])):
        columns = {"sur": today["sur"], **{k: moved(rows[n], surface[n] - meters) if meters else rows[n] for k, n in MOVED.items()}}
        table_tw = {k: column_tw(c) for k, c in columns.items()}
        series[name], diffs[name] = engine_table(columns), differences(lambda c, t=table_tw: t[STATION_PROFILE[c]])
    best, compared = f"seis_mas_{EXTENSIONS_M[0]}_m", ("hoy_a_1200_m", f"seis_mas_{EXTENSIONS_M[0]}_m", "tres_recolocadas", f"tres_recolocadas_mas_{EXTENSIONS_M[0]}_m")

    groups = episodes({i for flags in poi_wet.values() for i, w in enumerate(flags) if w})

    def gain(name, rule):
        def statistic(hours):
            pairs = [(rule(series[name][p[0]][i], p[6]), rule(series["hoy"][p[0]][i], p[6])) for p in pois for i in hours if poi_wet[p[0]][i]]
            return 100 * (st.mean(a for a, _ in pairs) - st.mean(b for _, b in pairs)) if pairs else None
        return interval(groups, statistic)

    def error_change(name):
        keys = {i: [c for c, k in diffs["hoy"] if k == i and (c, k) in diffs[name] and station_wet[c][k]] for i in range(len(times))}
        def statistic(hours):
            pairs = [(abs(diffs[name][c, i]), abs(diffs["hoy"][c, i])) for i in hours for c in keys[i]]
            return st.mean(a - b for a, b in pairs) if pairs else None
        return interval(groups, statistic)

    def by_node():
        """Cuánto depende la cobertura del nodo elegido: todas las combinaciones de nodos bajos de cada zona, sin prolongar."""
        fixed = {k: diag(c) for k, c in today.items()}
        group = {k: [p for p in pois if k in profiles_of(p)] for k in ("norte", "aran", "pallars")}
        hits = lambda k, n: sum(affirmable(lowest([hourly_low[n][i]] + [fixed["sur"][i]] * ("sur" in profiles_of(p))), p[6]) for p in group[k] for i, w in enumerate(poi_wet[p[0]]) if w)
        hourly_low = {n: diag(rows[n]) for n in low}
        found = {k: {n: hits(k, n) for n in low if REGION[k](n)} for k in group}
        rest = sum(affirmable(h, p[6]) for p in pois if profiles_of(p) == ("sur",) for h, w in zip(series["hoy"][p[0]], poi_wet[p[0]]) if w)
        total = sum(sum(w) for w in poi_wet.values())
        values = sorted(100 * (rest + a + b + c) / total for a in found["norte"].values() for b in found["aran"].values() for c in found["pallars"].values())
        rainy = {k: sum(sum(poi_wet[p[0]]) for p in group[k]) for k in group}
        return {"combinaciones": len(values), "min_pct": round(values[0], 1), "mediana_pct": round(st.median(values), 1), "max_pct": round(values[-1], 1),
                "por_perfil_pct": {k: {"nodos": len(v), "min": round(100 * min(v.values()) / rainy[k], 1), "max": round(100 * max(v.values()) / rainy[k], 1), "elegido": round(100 * v[MOVED[k]] / rainy[k], 1)} for k, v in found.items()}}

    valley = []
    for code, (_, _, _, alt) in stations.items():
        node = near(code, real)
        if alt < surface[node] and surface[node] - alt <= max(EXTENSIONS_M) and any(c == code for c, _ in observed):
            col = column_tw(moved(rows[node], alt))
            valley.append((code, alt, surface[node] - alt, [(col[i][0]["Tw"] - obs, station_wet[code][i]) for (c, i), obs in observed.items() if c == code]))
    warm = lambda columns: [(n, i) for n, c in columns.items() for i, h in enumerate(diag(c)) if h["capa_calida"]]
    count = lambda found: {"horas_columna": len(found), "horas_distintas": len({i for _, i in found}), "horas_columna_con_precipitacion": sum(wet[n][i] for n, i in found)}
    more = {}
    for number in (4, 6, 8, 12, len(low)):
        nodes_ = spread(low, number)
        tw_ = {n: column_tw(rows[n]) for n in nodes_}
        diag_ = {n: diag(rows[n]) for n in nodes_}
        free = {p[0]: diag_[closest(nodes_, p[2:4])] for p in pois}
        more[str(number)] = {**coverage(free), "tw_estaciones_altas_con_precipitacion": contrast(differences(lambda c: tw_[closest(nodes_, base[c])]))["con_precipitacion"],
                             "km_maximo_a_una_columna": round(max(min(km(n, c) for n in nodes_) for c in CELLS))}
    own = {n: diag(rows[n]) for n in {closest(nodes, p[2:4]) for p in pois}}
    south = {p[0] for p in pois if profiles_of(p) == ("sur",)}
    wet_hours = [sum(poi_wet[p[0]][i] for p in pois for i in g) for g in groups]
    return {
        "modelo": data["modelo"], "desde": times[0], "hasta": times[-1], "horas": len(times), "nodos": len(nodes), "nodos_bajos": len(low),
        "horas_observadas": len(observed), "estaciones_con_datos": len({c for c, _ in observed}), "estaciones_altas": len({c for c, _ in observed if stations[c][3] > 1500}),
        "altitud_usada_y_superficie_del_nodo_m": {k: {"motor": GROUND[k], "nodo_arpege_mas_cercano": round(surface[n])} for k, n in home.items()},
        "seis_columnas": [[*n, round(surface[n])] for n in chosen],
        "opciones": {k: {**coverage(series[k]), "tw_estaciones_altas": contrast(diffs[k])} for k in series},
        "mismas_horas_que_hoy": {k: contrast(diffs[k], common=diffs["hoy"])["con_precipitacion"] for k in ("hoy", *compared)},
        "perfil_sur": {k: coverage(series[k], south) for k in ("hoy", *compared)},
        "perfiles_norte_aran_pallars": {k: coverage(series[k], {p[0] for p in pois if "sur" not in profiles_of(p)}) for k in ("hoy", *compared)},
        "episodios": {"numero": len(groups), "puntos_hora": sum(wet_hours), "mayor_pct": round(100 * max(wet_hours) / sum(wet_hours)),
                      "ic95_fase_afirmable_menos_hoy": {k: gain(k, affirmable) for k in compared},
                      "ic95_cota_conocida_menos_hoy": {k: gain(k, lambda h, z: known(h, z) is not None) for k in compared},
                      "ic95_error_tw_menos_hoy_c": {k: error_change(k) for k in compared}},
        "valles_prolongando_hasta_la_estacion": {**split(x for *_, rows_ in valley for x in rows_), "por_estacion": {c: {"alt_m": alt, "baja_m": round(gap), **split(rows_)["con_precipitacion"]} for c, alt, gap, rows_ in valley}},
        "capa_calida": {"seis": count(warm(real)), **{f"seis_mas_{m}_m": count(warm({n: moved(rows[n], surface[n] - m) for n in chosen})) for m in EXTENSIONS_M}},
        "capa_calida_por_perfil": {"tres_recolocadas": count(warm({n: rows[n] for n in MOVED.values()})), "tres_recolocadas_mas_150_m": count(warm({n: moved(rows[n], surface[n] - 150) for n in MOVED.values()})),
                                   "sur_como_hoy": count(warm({home["sur"]: today["sur"]})), "sur_con_superficie_real": count(warm({home["sur"]: rows[home["sur"]]}))},
        "sensibilidad_al_nodo": by_node(), "numero_de_columnas_sin_vertiente": more, "nodo_propio": coverage({p[0]: own[closest(nodes, p[2:4])] for p in pois}),
        "fase_afirmable_por_punto_pct": {p[0]: {"alt_m": p[6], "perfil": "+".join(profiles_of(p)), **{k: round(100 * st.mean([affirmable(h, p[6]) for h, w in zip(series[k][p[0]], poi_wet[p[0]]) if w] or [0])) for k in ("hoy", "tres_recolocadas", f"tres_recolocadas_mas_{EXTENSIONS_M[0]}_m")}} for p in pois}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sonda", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    raw = args.sonda.read_bytes()
    result = {"sha256_sonda": hashlib.sha256(raw).hexdigest(), **study(json.loads(gzip.decompress(raw)))}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
