"""Estudio sin red: ¿cuántos perfiles, y dónde, hacen falta para dar la cota de nieve en todo el mapa?

Lee la salida de `cota_malla_sonda.py` y usa `profile_diag` del motor tal cual: compara dónde se pide la columna, no fórmulas
nuevas. El contraste es con el bulbo húmedo (Tw) medido en estaciones de Meteocat; la cota en sí no se ha observado. EXPERIMENTAL.
"""
import argparse
import gzip
import hashlib
import json
import math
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
EXTEND_M = 250                                                            # prolongación máxima bajo la superficie del modelo que se prueba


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
    """`sobre_cota_copo` del motor: None = no se puede decir."""
    level = hour["cota_copo_m"]
    if level is None:
        return None
    return True if altitude >= level else None if hour["cota_estado"] == "CENSURADA_SUPERFICIE" else False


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
    hourly, tw = {n: diag(rows[n]) for n in nodes}, {n: column_tw(rows[n]) for n in nodes}
    today_hourly, today_tw = {k: diag(v) for k, v in today.items()}, {k: column_tw(v) for k, v in today.items()}
    base = {c: (c_[1], c_[2]) for c, c_ in stations.items()}

    def coverage(pick):
        flags = [(known(hour, p[6]) is not None, w) for p in pois for hour, w in zip(pick(p), wet[closest(nodes, p[2:4])])]
        return {"todas_pct": round(100 * st.mean(k for k, _ in flags), 1), "con_precipitacion_pct": round(100 * st.mean(k for k, w in flags if w), 1)}

    def contrast(pick, keep=lambda code: stations[code][3] > 1500, common=None):
        out, asked = [], 0
        for (code, i), obs in observed.items():
            if not keep(code):
                continue
            asked += 1
            model = pirineo.fase.lerp(pick(code)[i], stations[code][3], "Tw")
            if model is not None and (common is None or pirineo.fase.lerp(common(code)[i], stations[code][3], "Tw") is not None):
                out.append((model - obs, wet[closest(nodes, base[code])][i]))
        return {**split(out), "horas_con_dato_pct": round(100 * len(out) / asked, 1) if asked else None}

    def engine(poi):
        return [min((today_hourly[k][i] for k in profiles_of(poi)), key=lambda h: h["cota_copo_m"] if h["cota_copo_m"] is not None else 1e9) for i in range(len(times))]

    def engine_tw(code):
        return today_tw[STATION_PROFILE[code]]

    options = {}
    for count in (4, 6, 8, 12, len(low)):
        chosen = spread(low, count)
        options[str(count)] = {"nodos": [[*n, round(surface[n])] for n in chosen] if count <= 12 else "todos los bajos",
                               "se_puede_decir": coverage(lambda p: hourly[closest(chosen, p[2:4])]),
                               "tw_estaciones_altas": contrast(lambda c: tw[closest(chosen, base[c])]),
                               "km_maximo_a_una_columna": round(max(min(km(n, c) for n in chosen) for c in CELLS)),
                               "unidades_por_ciclo": round(count * 1.9, 1)}
    six = spread(low, 6)
    longer = {n: moved(rows[n], surface[n] - EXTEND_M) for n in six}
    longer_hourly, longer_tw = {n: diag(c) for n, c in longer.items()}, {n: column_tw(c) for n, c in longer.items()}
    valley, valley_near = [], []
    for code, (_, _, _, alt) in stations.items():
        node = closest(six, base[code])
        if 800 <= alt < surface[node]:
            col = column_tw(moved(rows[node], alt))
            found = [(col[i][0]["Tw"] - obs, wet[closest(nodes, base[code])][i]) for (c, i), obs in observed.items() if c == code]
            valley += found
            valley_near += found if surface[node] - alt <= EXTEND_M else []
    warm = {name: {"todas": sum(bool(h["capa_calida"]) for n in six for h in table[n]),
                   "con_precipitacion": sum(bool(h["capa_calida"]) and w for n in six for h, w in zip(table[n], wet[n]))}
            for name, table in (("sin_prolongar", hourly), ("prolongadas", longer_hourly))}
    share = lambda hours, alt: round(100 * st.mean(known(h, alt) is not None for h in hours))
    return {
        "modelo": data["modelo"], "desde": times[0], "hasta": times[-1], "horas": len(times), "nodos": len(nodes), "nodos_bajos": len(low),
        "horas_observadas": len(observed),
        "superficie_m": {k: {"terreno_del_punto_que_usa_el_motor": GROUND[k], "superficie_real_de_arpege": round(surface[n])} for k, n in home.items()},
        "motor_hoy": {"se_puede_decir": coverage(engine), "tw_estaciones_altas": contrast(engine_tw), "unidades_por_ciclo": 11.6},
        "nodo_propio": {"se_puede_decir": coverage(lambda p: hourly[closest(nodes, p[2:4])]), "tw_estaciones_altas": contrast(lambda c: tw[closest(nodes, base[c])])},
        "columnas_bajas": options,
        "seis_en_las_horas_en_que_hoy_hay_dato": contrast(lambda c: tw[closest(six, base[c])], common=engine_tw),
        "seis_prolongadas_250_m": {"se_puede_decir": coverage(lambda p: longer_hourly[closest(six, p[2:4])]), "tw_estaciones_altas": contrast(lambda c: longer_tw[closest(six, base[c])]),
                                   "tw_en_valles_hasta_250_m_bajo_la_superficie": split(valley_near), "tw_en_todos_los_valles": split(valley)},
        "horas_con_capa_calida_en_las_seis": warm,
        "por_punto_pct_de_horas_en_que_se_sabe": {p[0]: {"alt_m": p[6], "hoy": share(engine(p), p[6]), "seis": share(hourly[closest(six, p[2:4])], p[6]),
                                                          "seis_prolongadas": share(longer_hourly[closest(six, p[2:4])], p[6])} for p in pois}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sonda", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    raw = args.sonda.read_bytes()
    result = {"sha256_sonda": hashlib.sha256(raw).hexdigest(), **study(json.loads(gzip.decompress(raw)))}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
