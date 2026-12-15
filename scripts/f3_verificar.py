#!/usr/bin/env python3
"""Verificación de una emisión congelada de F3: ¿mejora el relieve (A, B, C) al modelo sin ajuste (bruto)?

    python3 scripts/f3_verificar.py docs/datos/previsiones/<emisión>/prevision.json \\
        docs/datos/previsiones/<emisión>/observado-nieve.csv [--salida informe.json]

El CSV observado tiene una fila por estación y cota: `estacion,cota_m,desde,hasta,nieve_nueva_cm,fuente`.
`nieve_nueva_cm` es la nieve NATURAL caída en [desde, hasta] (fechas UTC incluidas), no el espesor del parte:
el espesor mezcla nieve producida, compactación y fusión. Una fila sin valor es UNKNOWN y no entra en la cuenta.

Para cada variante calcula, sobre las filas con dato:
  - error absoluto de la mediana (MAE) y sesgo medio (previsto − observado);
  - CRPS empírico con los tres cuantiles publicados (p10, p50, p90) como aproximación del reparto del ensemble;
Si el periodo cubre todos los días publicados se usan los cuantiles del total por miembro; si es un subperiodo,
la suma de cuantiles diarios (aproximación: sobrestima la dispersión). Cada fila dice qué método se usó.
  - acierto del intervalo p10–p90 (fracción de observaciones dentro).
Con menos de 5 filas válidas el veredicto es INSUFICIENTE: no se declara ganador. No calibra nada por sí solo.
"""
import argparse
import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

VARIANTES = {"bruto": "nieve_cm_p10_p50_p90", "A": "nieve_cm_relieve_A_p10_p50_p90", "B": "nieve_cm_relieve_B_p10_p50_p90",
             "C": "nieve_cm_relieve_C_p10_p50_p90"}
N_MIN = 5


def suma_cuantiles(diario: dict, desde: str, hasta: str, clave: str):
    """Suma por día de p10, p50 y p90 en [desde, hasta]. Aproximación: la suma de cuantiles no es el cuantil de la
    suma (lo sobrestima en las colas); se declara. UNKNOWN si algún día del periodo falta o es UNKNOWN."""
    try:
        d0, d1 = date.fromisoformat(desde), date.fromisoformat(hasta)
    except (TypeError, ValueError):
        return None
    if d1 < d0:
        return None
    dias = [(d0 + timedelta(days=k)).isoformat() for k in range((d1 - d0).days + 1)]
    if any(d not in diario for d in dias):  # periodo no cubierto día a día por la emisión: UNKNOWN
        return None
    acc = [0.0, 0.0, 0.0]
    for d in dias:
        v = diario[d]
        if not isinstance(v, dict) or not isinstance(v.get(clave), list) or None in v[clave]:
            return None
        acc = [a + b for a, b in zip(acc, v[clave])]
    return acc


def crps_tres(q, obs):
    """CRPS de un reparto con tres miembros equiprobables (p10, p50, p90): E|X−y| − ½·E|X−X'|."""
    e1 = sum(abs(x - obs) for x in q) / 3
    e2 = sum(abs(a - b) for a in q for b in q) / 9
    return e1 - 0.5 * e2


TOTALES = {"bruto": "nieve_10d_cm_p10_p50_p90", "A": "nieve_10d_cm_relieve_A_p10_p50_p90",
           "B": "nieve_10d_cm_relieve_B_p10_p50_p90", "C": "nieve_10d_cm_relieve_C_p10_p50_p90"}


def cuantiles_periodo(cota: dict, desde: str, hasta: str, variante: str):
    """Si [desde, hasta] cubre todos los días publicados, usa el total por miembro (cuantiles correctos del total);
    si no, la suma de cuantiles diarios (aproximación declarada en `metodo`). Un periodo observado que se sale de
    los días publicados es UNKNOWN: no se compara con un total más corto."""
    dias = sorted(cota.get("diario", {}))
    if dias and desde == dias[0] and hasta == dias[-1]:
        q = cota.get(TOTALES[variante])
        if isinstance(q, list) and None not in q:
            return q, "total_por_miembro"
        return None, "total_por_miembro"
    return suma_cuantiles(cota.get("diario", {}), desde, hasta, VARIANTES[variante]), "suma_cuantiles_diarios"


def variantes_presentes(cota: dict) -> list[str]:
    """Variantes que la emisión publica en esta cota (en algún día o en el total), aunque su valor sea UNKNOWN."""
    diario = cota.get("diario", {})
    return [v for v in VARIANTES
            if TOTALES[v] in cota or any(isinstance(d, dict) and VARIANTES[v] in d for d in diario.values())]


def verificar(prev: dict, obs_rows: list[dict]) -> dict:
    res = {v: {"n": 0, "mae": 0.0, "sesgo": 0.0, "crps": 0.0, "dentro_p10_p90": 0} for v in VARIANTES}
    filas = []
    for r in obs_rows:
        try:
            y = float(r["nieve_nueva_cm"])
        except (TypeError, ValueError):
            continue
        est = prev.get("estaciones", {}).get(r["estacion"])
        cota = (est or {}).get("cotas", {}).get(str(int(float(r["cota_m"]))))
        if not cota:
            continue
        fila = {"estacion": r["estacion"], "cota_m": r["cota_m"], "observado_cm": y}
        presentes = variantes_presentes(cota)
        for v in VARIANTES:
            fila[v], fila["metodo"] = cuantiles_periodo(cota, r["desde"], r["hasta"], v)
        filas.append(fila)
        # Las variantes que la emisión publica se comparan sobre las mismas filas; una variante que la emisión
        # no publica (p. ej. C en emisiones anteriores) no descarta la fila.
        if not presentes or any(fila[v] is None for v in presentes):
            continue
        for v in presentes:
            q = fila[v]
            s = res[v]
            s["n"] += 1
            s["mae"] += abs(q[1] - y)
            s["sesgo"] += q[1] - y
            s["crps"] += crps_tres(q, y)
            s["dentro_p10_p90"] += q[0] <= y <= q[2]
    for s in res.values():
        if s["n"]:
            for k in ("mae", "sesgo", "crps"):
                s[k] = round(s[k] / s["n"], 2)
            s["dentro_p10_p90"] = round(s["dentro_p10_p90"] / s["n"], 2)
    con_dato = [s for s in res.values() if s["n"]]
    comunes = min((s["n"] for s in con_dato), default=0)     # una variante ausente en la emisión (p. ej. C) no cuenta
    if comunes < N_MIN:
        veredicto = {"estado": "INSUFICIENTE", "motivo": f"{comunes} filas válidas comunes (< {N_MIN})"}
    else:
        mejor = min((v for v in res if res[v]["n"]), key=lambda v: res[v]["crps"])
        veredicto = {"estado": "OK", "mejor_crps": mejor,
                     "mejora_vs_bruto_crps": round(res["bruto"]["crps"] - res[mejor]["crps"], 2)}
    return {"metricas": res, "veredicto": veredicto, "filas": filas,
            "nota": "muestra pequeña y una sola emisión: no es una calibración; suma de cuantiles diarios aproximada"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("prevision", type=Path)
    ap.add_argument("observado", type=Path)
    ap.add_argument("--salida", type=Path)
    a = ap.parse_args(argv)
    prev = json.loads(a.prevision.read_text(encoding="utf-8"))
    with a.observado.open(encoding="utf-8", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if not (r.get("estacion") or "").startswith("#")]
    out = verificar(prev, rows)
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    if a.salida:
        a.salida.write_text(txt + "\n", encoding="utf-8")
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
