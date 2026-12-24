"""Estudio sin red: ¿qué perfiles hacen falta para dar la cota de nieve en todo el mapa? Lee la salida de `cota_malla_sonda.py`.

Usa `profile_diag` del motor tal cual, así que compara colocaciones y densidades, no fórmulas nuevas. No mide aciertos:
no hay observaciones de cota con que contrastar. EXPERIMENTAL.
"""
import argparse
import gzip
import json
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import pirineo  # noqa: E402

NAMES = ("norte", "sur", "aran", "pallars")


def diag(row):
    return pirineo.profile_diag({**row["hourly"], "_elevation": row.get("elevation")})


def known(hour, altitude):
    """Lo mismo que decide si `sobre_cota_copo` se puede afirmar: None = no se sabe."""
    level = hour["cota_copo_m"]
    if level is None:
        return None
    if altitude >= level:
        return True
    return None if hour["cota_estado"] == "CENSURADA_SUPERFICIE" else False


def why(hour, altitude):
    if known(hour, altitude) is not None:
        return "se_sabe"
    return hour["cota_estado"] if hour["cota_copo_m"] is None else "bajo_superficie"


def profile_of(poi):
    ident, _, _, _, _, zone, _ = poi
    side = pirineo.VERTIENTE_PUNTO.get(ident) or pirineo.VERTIENTE_ZONA.get(zone)
    return (pirineo.PERFIL_ZONA[zone],) if zone in pirineo.PERFIL_ZONA else ("norte", "sur") if side == "divisoria" else (side,)


def share(counter):
    total = sum(counter.values())
    return {k: round(100 * v / total, 1) for k, v in sorted(counter.items(), key=lambda x: -x[1])}


def tally(pairs):
    out = {}
    for hour, altitude in pairs:
        reason = why(hour, altitude)
        out[reason] = out.get(reason, 0) + 1
    return share(out)


def nearest(nodes, lat, lon):
    return min(nodes, key=lambda n: ((n[0] - lat) * 111.2) ** 2 + ((n[1] - lon) * 82) ** 2)


def bilinear(field, lat, lon, lats, lons):
    """None si falta algún vértice con peso: no se rellena."""
    i = max(k for k, v in enumerate(lats) if v <= lat + 1e-9)
    j = max(k for k, v in enumerate(lons) if v <= lon + 1e-9)
    i, j = min(i, len(lats) - 2), min(j, len(lons) - 2)
    u, v = (lat - lats[i]) / (lats[i + 1] - lats[i]), (lon - lons[j]) / (lons[j + 1] - lons[j])
    total = 0.0
    for a, b, w in ((i, j, (1 - u) * (1 - v)), (i, j + 1, (1 - u) * v), (i + 1, j, u * (1 - v)), (i + 1, j + 1, u * v)):
        if w < 1e-9:
            continue
        x = field.get((lats[a], lons[b]))
        if x is None:
            return None
        total += w * x
    return total


def collect(answers, prefix):
    out = {}
    for name, block in answers.items():
        if name.startswith(prefix) and block["estado"] == "OK":
            out.update({tuple(p): d for p, d in zip(block["puntos"], block["datos"])})
    return out


def percentiles(values):
    values = sorted(abs(v) for v in values)
    if not values:
        return None
    return {"n": len(values), "mediana_m": round(st.median(values)), "p90_m": round(values[int(.9 * (len(values) - 1))]), "max_m": round(values[-1])}


def density(nodes, tw0, step_lat, step_lon, offsets=((0, 0),)):
    """Error de interpolar Tw0 desde una malla más abierta, medido en los nodos que se quitan."""
    lats, lons = sorted({n[0] for n in nodes}), sorted({n[1] for n in nodes})
    errors = []
    for oi, oj in offsets:
        la, lo = lats[oi::step_lat], lons[oj::step_lon]
        if len(la) < 2 or len(lo) < 2:
            continue
        for hour in range(len(next(iter(tw0.values())))):
            field = {(a, b): tw0[(a, b)][hour] for a in la for b in lo}
            for node in nodes:
                if node[0] in la and node[1] in lo or not (la[0] <= node[0] <= la[-1] and lo[0] <= node[1] <= lo[-1]):
                    continue
                truth, guess = tw0[node][hour], bilinear(field, node[0], node[1], la, lo)
                if truth is not None and guess is not None:
                    errors.append(guess - truth)
    return percentiles(errors)


def main(source, out):
    probe = json.loads(gzip.decompress(source.read_bytes()))
    answers, pois = probe["respuestas"], pirineo.POIS
    report = {"pedido_utc": probe["pedido_utc"], "modelo": probe["modelo"], "coste_estimado": probe["coste_estimado"],
              "estados": {k: v["estado"] for k, v in answers.items()}}
    today = dict(zip(NAMES, answers["motor_hoy"]["datos"]))
    real = dict(zip(NAMES, answers["motor_nan"]["datos"]))
    report["superficies_m"] = {k: {"motor_hoy": today[k]["elevation"], "modelo_real": real[k]["elevation"]} for k in NAMES}
    d_today, d_real = {k: diag(v) for k, v in today.items()}, {k: diag(v) for k, v in real.items()}
    report["mismo_punto_tw0_hoy_menos_real"] = {k: percentiles([a["tw0_m"] - b["tw0_m"] for a, b in zip(d_today[k], d_real[k])
                                                               if a["tw0_m"] is not None and b["tw0_m"] is not None]) for k in NAMES}

    grid = collect(answers, "malla_")
    base = {n: {"elevation": r.get("elevation"), "hourly": {k: v for k, v in r["hourly"].items() if not any(k.endswith(f"_{p}hPa") for p in (950, 900, 800, 750))}} for n, r in grid.items()}
    nodes, d_grid = list(base), {n: diag(r) for n, r in base.items()}
    surf = {n: base[n]["elevation"] for n in nodes}
    report["malla"] = {"nodos": len(nodes), "superficie_modelo_m": {"min": min(surf.values()), "mediana": st.median(surf.values()), "max": max(surf.values())}}
    hours = range(len(next(iter(d_grid.values()))))

    def engine(table):
        return [(min((table[k][h] for k in profile_of(p)), key=lambda x: x["cota_copo_m"] if x["cota_copo_m"] is not None else 1e9), p[6]) for p in pois for h in hours]
    report["se_puede_decir_pct"] = {
        "motor_hoy": tally(engine(d_today)), "mismos_4_puntos_superficie_real": tally(engine(d_real)),
        "nodo_mas_cercano_0.1": tally([(d_grid[nearest(nodes, p[2], p[3])][h], p[6]) for p in pois for h in hours])}
    report["por_punto_pct_se_sabe"] = {p[0]: {"alt_m": p[6], "hoy": round(100 * sum(known(x, a) is not None for x, a in engine(d_today)[i * len(hours):(i + 1) * len(hours)]) / len(hours)),
                                              "nodo": round(100 * sum(known(d_grid[nearest(nodes, p[2], p[3])][h], p[6]) is not None for h in hours) / len(hours)),
                                              "superficie_nodo_m": surf[nearest(nodes, p[2], p[3])]} for i, p in enumerate(pois)}
    agree = [known(a, alt) == known(d_grid[nearest(nodes, p[2], p[3])][h], alt) for (a, alt), (p, h) in zip(engine(d_today), [(p, h) for p in pois for h in hours])
             if known(a, alt) is not None and known(d_grid[nearest(nodes, p[2], p[3])][h], alt) is not None]
    report["coinciden_cuando_ambos_saben_pct"] = round(100 * sum(agree) / len(agree), 1)

    full = {n: diag(r) for n, r in grid.items()}
    report["niveles_extra_cambian_tw0"] = percentiles([a["tw0_m"] - b["tw0_m"] for n in nodes for a, b in zip(full[n], d_grid[n]) if a["tw0_m"] is not None and b["tw0_m"] is not None and "CENS" not in a["cota_estado"] + b["cota_estado"]])
    past = collect(answers, "pasado_")
    for label, table in (("previsto_72h", d_grid), ("pasado", {n: diag(r) for n, r in past.items()} if past else {})):
        if not table:
            report["densidad_" + label] = "UNKNOWN: sin datos"
            continue
        clean = {n: [x["tw0_m"] if x["cota_estado"] == "OK" else None for x in rows] for n, rows in table.items()}
        report["densidad_" + label] = {"horas": len(next(iter(clean.values()))), "horas_con_cota_pct": round(100 * sum(v is not None for r in clean.values() for v in r) / sum(len(r) for r in clean.values()), 1),
                                       "0.2x0.2": density(list(clean), clean, 2, 2, ((0, 0), (0, 1))), "0.3x0.3": density(list(clean), clean, 3, 3, ((0, 0), (0, 1), (0, 2)))}
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sonda", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    main(args.sonda, args.out)
