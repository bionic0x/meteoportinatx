#!/usr/bin/env python3
"""F3-C: exposición de las carreteras del Pirineo oriental a 10 días, adaptada al relieve. EXPERIMENTAL, en sombra.

    python3 scripts/f3_carreteras.py salida.json [--dias 10] [--sin-arome]

No es el estado de la vía ni un aviso: para eso, SCT, Bison Futé, Mobilitat Andorra e Inforoute 66
(`pirineo_carreteras.estado_oficial`). Probabilidades = fracción de miembros, sin calibrar.

Datos: ECMWF IFS ENS 0,25° (51 miembros, Open-Meteo, superficie real del modelo) en los nodos de la malla que
rodean el trazado; AROME-France HD (1,3 km, determinista) en cada muestra para los días 0–2.

Por muestra de cada vía (`pirineo_orografia.json`, trazado aproximado):
1. Columna válida (`relieve_prevision.columna_valida`): de los cuatro nodos que la rodean, el de superficie más alta
   que quede por debajo de la muestra. Sin ninguno: la muestra es UNKNOWN (no se extrapola bajo el terreno del modelo).
2. Cota de copo = altura de Tw = 0 °C en el perfil − 300 m (regla del motor), menos la fusión con la precipitación
   realzada por el relieve de la muestra (`pirineo_orografia.cota_efectiva`). Nieve cayendo si la muestra está por encima.
3. Nieve acumulada en la muestra: precipitación × factor de relieve B × relación nieve/agua según Tw (heurística de F3).
4. Ventisca: ≥ 3 h con viento a 700 hPa × k(abrigo de la muestra en ese rumbo) ≥ 60 km/h y ≥ 2 cm en las 48 h previas.
   Sin tabla de abrigo en la muestra: UNKNOWN (no «expuesta»).
5. Rehielo: T ≤ −1 °C hasta 18 h después de lluvia, aguanieve o fusión (T > +2 °C con nieve reciente).
6. Hielo por niebla o escarcha: ≥ 3 h seguidas con T ≤ 0 °C, humedad ≥ 95 % y sin precipitación (HIPÓTESIS).
7. Cubeta fría: mínima nocturna en cada muestra de fondo de cuenca con su propio CPI (`tmin_cubeta`).
8. Túneles (Envalira, Puymorens): los km se publican por el puerto y por el túnel (sin el tramo evitado).
Coeficientes sin calibrar (HIPÓTESIS); contraste en `ledger_carreteras.py`.
"""
import argparse
import json
import math
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import pirineo_orografia as oro  # noqa: E402
import relieve_prevision as rel  # noqa: E402
from weather_core import pressure_hpa_at, wet_bulb_psychro  # noqa: E402
from f3_prevision10d import miembros, noche, pct, slr, td  # noqa: E402

URL_ENS = "https://ensemble-api.open-meteo.com/v1/ensemble?"
URL_DET = "https://api.open-meteo.com/v1/forecast?"
HV = ("temperature_2m,relative_humidity_2m,precipitation,cloud_cover,"
      "temperature_850hPa,relative_humidity_850hPa,geopotential_height_850hPa,"
      "temperature_700hPa,relative_humidity_700hPa,geopotential_height_700hPa,wind_speed_700hPa,wind_direction_700hPa")
EXCLUIR = {"d613_pailheres"}           # cerrada en invierno
COTA_COPO_DESCENSO = 300.0
PR_MIN = 0.1
VENTISCA_KMH, VENTISCA_H, VENTISCA_CM = 60.0, 3, 2.0
REHIELO_T, REHIELO_H = -1.0, 18
CUBETA_FUERTE_C = -10.0
NIEBLA_H = 3
AROME_TROZO = 50


def get(url, q):
    with urllib.request.urlopen(url + urllib.parse.urlencode(q), timeout=240) as r:
        d = json.loads(r.read())
    if isinstance(d, dict) and d.get("error"):
        raise RuntimeError(d.get("reason"))
    return d if isinstance(d, list) else [d]


def perfil(zs, t2, rh2, niv):
    """Puntos (z, T, Td) del perfil del miembro: superficie del modelo y niveles por encima de ella."""
    pts = []
    if None not in (zs, t2, rh2):
        pts.append((zs + 2, t2, td(t2, rh2)))
    for z, t, rh in niv:
        d = td(t, rh)
        if None not in (z, t, d) and (not pts or z > pts[0][0]):
            pts.append((z, t, d))
    return sorted(pts)


def t_en(pts, z):
    if not pts or z < pts[0][0] - 2 or z > pts[-1][0]:
        return None, None
    if z <= pts[0][0]:
        return pts[0][1], pts[0][2]
    for (za, ta, da), (zb, tb, db) in zip(pts, pts[1:]):
        if za <= z <= zb:
            w = (z - za) / (zb - za) if zb > za else 0
            return ta + w * (tb - ta), da + w * (db - da)
    return None, None


def altura_tw0(pts):
    """Altura más baja por encima de la cual Tw ≤ 0 en el perfil; −inf si toda la columna está bajo 0, +inf si
    nada lo está, None sin perfil. La regla del motor resta después 300 m."""
    tws = [(z, wet_bulb_psychro(t, d, pressure_hpa_at(z))) for z, t, d in pts]
    if not tws:
        return None
    if all(w <= 0 for _, w in tws):
        return -math.inf
    if tws[-1][1] > 0:
        return math.inf
    for (za, wa), (zb, wb) in zip(reversed(tws[:-1]), reversed(tws[1:])):
        if wb <= 0 < wa:
            return za + (zb - za) * wa / (wa - wb)
    return None


def rh_de(t, d):
    if t is None or d is None:
        return None
    return 100.0 * math.exp(17.62 * d / (243.12 + d)) / math.exp(17.62 * t / (243.12 + t))


def tramos(muestras):
    return [max(0.0, b["km"] - a["km"]) for a, b in zip(muestras, muestras[1:])]


def evitado(road, km_a, km_b):
    """¿El tramo [km_a, km_b] cae dentro del puerto evitado por un túnel?"""
    return any(t["km_puerto_evitado"][0] <= km_a and km_b <= t["km_puerto_evitado"][1] for t in road.get("tuneles", []))


def resumen_km(seg, flags_por_miembro, unk, road):
    """km p50/p90 de los tramos con alguna de sus dos muestras marcada, por el puerto y (si hay túnel) por el túnel.

    Sin ninguna muestra con columna válida: todo UNKNOWN (no 0 km)."""
    mm = road["muestras"]
    if all(unk):
        return {"p50_p90": "UNKNOWN", "p_algun_tramo": "UNKNOWN", "km_unknown": round(sum(seg), 1)}

    def km(fl, excluir):
        return sum(s for j, s in enumerate(seg)
                   if (fl[j] or fl[j + 1]) and not (excluir and evitado(road, mm[j]["km"], mm[j + 1]["km"])))
    out = {"p50_p90": [pct([km(f, False) for f in flags_por_miembro], .5), pct([km(f, False) for f in flags_por_miembro], .9)]}
    if road.get("tuneles"):
        out["por_tunel_p50_p90"] = [pct([km(f, True) for f in flags_por_miembro], .5),
                                    pct([km(f, True) for f in flags_por_miembro], .9)]
    out["p_algun_tramo"] = round(sum(any(f) for f in flags_por_miembro) / max(1, len(flags_por_miembro)), 2)
    out["km_unknown"] = round(sum(s for j, s in enumerate(seg) if unk[j] and unk[j + 1]), 1)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("salida", type=Path)
    ap.add_argument("--dias", type=int, default=10)
    ap.add_argument("--sin-arome", action="store_true")
    a = ap.parse_args(argv)
    doc = oro.load()
    if doc is None:
        raise SystemExit("tabla de relieve incompleta: UNKNOWN")
    roads = {k: r for k, r in doc["carreteras"].items() if k not in EXCLUIR}
    nodos = sorted({n for r in roads.values() for m in r["muestras"] for n in rel.celdas_vecinas(m["lat"], m["lon"])})
    data = get(URL_ENS, {"latitude": ",".join(str(n[0]) for n in nodos), "longitude": ",".join(str(n[1]) for n in nodos),
                         "elevation": ",".join("nan" for _ in nodos), "models": "ecmwf_ifs025", "hourly": HV,
                         "forecast_days": a.dias, "timezone": "GMT"})
    celdas = {}
    for n, d in zip(nodos, data):
        h = d["hourly"]
        celdas[n] = {"zs": d.get("elevation"), "time": h["time"], **{v: miembros(h, v) for v in HV.split(",")}}
    tt = next(iter(celdas.values()))["time"]
    dias = sorted({x[:10] for x in tt})
    nm = len(next(iter(celdas.values()))["temperature_2m"])
    # Perfil y altura de Tw = 0 por celda, miembro y hora (se reutilizan en todas las muestras de la celda)
    prof = {}
    for n, c in celdas.items():
        prof[n] = [[perfil(c["zs"], c["temperature_2m"][m][i], c["relative_humidity_2m"][m][i],
                           [(c["geopotential_height_850hPa"][m][i], c["temperature_850hPa"][m][i], c["relative_humidity_850hPa"][m][i]),
                            (c["geopotential_height_700hPa"][m][i], c["temperature_700hPa"][m][i], c["relative_humidity_700hPa"][m][i])])
                    for i in range(len(tt))] for m in range(nm)]
    h0 = {n: [[altura_tw0(p) for p in pm] for pm in prof[n]] for n in celdas}
    det = {}
    if not a.sin_arome:
        mu = [(rid, j, m) for rid, r in roads.items() for j, m in enumerate(r["muestras"])]
        for k in range(0, len(mu), AROME_TROZO):
            trozo = mu[k:k + AROME_TROZO]
            try:
                res = get(URL_DET, {"latitude": ",".join(str(m["lat"]) for _, _, m in trozo),
                                    "longitude": ",".join(str(m["lon"]) for _, _, m in trozo),
                                    "elevation": ",".join("nan" for _ in trozo), "models": "meteofrance_arome_france_hd",
                                    "hourly": "temperature_2m,relative_humidity_2m,precipitation",
                                    "forecast_days": 3, "timezone": "GMT"})
            except Exception:  # noqa: BLE001  un reintento; si vuelve a fallar, el bloque de días 0–2 queda UNKNOWN
                try:
                    res = get(URL_DET, {"latitude": ",".join(str(m["lat"]) for _, _, m in trozo),
                                        "longitude": ",".join(str(m["lon"]) for _, _, m in trozo),
                                        "elevation": ",".join("nan" for _ in trozo), "models": "meteofrance_arome_france_hd",
                                        "hourly": "temperature_2m,relative_humidity_2m,precipitation",
                                        "forecast_days": 3, "timezone": "GMT"})
                except Exception:  # noqa: BLE001
                    res = [None] * len(trozo)
            for (rid, j, _), d in zip(trozo, res):
                det[(rid, j)] = d
    out = {"emitido_utc": datetime.now(timezone.utc).isoformat(timespec="minutes"),
           "clase": "EXPERIMENTAL (sombra) — no es el estado de la vía ni un aviso",
           "fuente": "Open-Meteo: ECMWF IFS ENS 0,25° (51) en nodos vecinos; AROME-France HD 1,3 km (días 0–2)",
           "hipotesis": {"k_abrigo": rel.K_ABRIGO, "ventisca": f"≥{VENTISCA_H} h con v700·k ≥ {VENTISCA_KMH} km/h y ≥ {VENTISCA_CM} cm en 48 h",
                         "rehielo": f"T ≤ {REHIELO_T} °C hasta {REHIELO_H} h tras agua",
                         "niebla": f"≥ {NIEBLA_H} h con T ≤ 0 °C, HR ≥ {rel.NIEBLA_HR_MIN} % y sin precipitación",
                         "nieve": "factor de relieve B; relación nieve/agua de F3"},
           "nodos": {f"{n[0]},{n[1]}": c["zs"] for n, c in celdas.items()}, "carreteras": {}}
    for rid, r in roads.items():
        mm = r["muestras"]
        seg = tramos(mm)
        celda_de = []
        for m in mm:
            c = rel.columna_valida([{"zs": celdas[n]["zs"], "n": n} for n in rel.celdas_vecinas(m["lat"], m["lon"])], m["z"])
            celda_de.append(c["n"] if c else None)
        unk = [c is None for c in celda_de]
        fl = {k: {dd: [] for dd in dias} for k in ("nieve", "ventisca", "rehielo", "niebla")}
        cm_alto = {dd: [] for dd in dias}
        cub = {}
        j_alto = max(range(len(mm)), key=lambda j: mm[j]["z"])
        for m in range(nm):
            f_m = {k: {dd: [False] * len(mm) for dd in dias} for k in fl}
            cm_m = {dd: 0.0 for dd in dias}
            tmin_cub = {}
            for j, s in enumerate(mm):
                n = celda_de[j]
                if n is None:
                    continue
                c = celdas[n]
                nieve_h, mojado, vent_h, niebla_run = [], -999, {dd: 0 for dd in dias}, 0
                for i, iso in enumerate(tt):
                    dd = iso[:10]
                    t, d = t_en(prof[n][m][i], s["z"])
                    pr_raw = c["precipitation"][m][i]
                    # Precipitación ausente: la hora queda sin cobertura (UNKNOWN), no se cuenta como seca.
                    pr = None if pr_raw is None else max(0.0, pr_raw)
                    wd, wk = c["wind_direction_700hPa"][m][i], c["wind_speed_700hPa"][m][i]
                    cm_h = 0.0
                    if pr is not None and pr >= PR_MIN and h0[n][m][i] is not None and t is not None:
                        f = rel.factores(s, doc, wd, wk)
                        fb = f["B"] or 1.0
                        h = h0[n][m][i]
                        cota = -math.inf if h == -math.inf else math.inf if h == math.inf else \
                            oro.cota_efectiva(h - COTA_COPO_DESCENSO, pr,
                                              oro.forzamiento(s, doc, wd, None if wk is None else wk / 3.6)
                                              if f["estado"] == "OK" else {"estado": "UNKNOWN"}).get("cota_copo_efectiva_m")
                        if cota is None:
                            cota = h - COTA_COPO_DESCENSO
                        if s["z"] >= cota:
                            f_m["nieve"][dd][j] = True
                        tw = wet_bulb_psychro(t, d, pressure_hpa_at(s["z"]))
                        if tw <= 0.5:
                            cm_h = pr * fb * slr(tw) / 10.0
                        else:
                            mojado = i
                    nieve_h.append(cm_h)
                    if j == j_alto:
                        cm_m[dd] += cm_h
                    reciente = sum(nieve_h[max(0, i - 48):i + 1])
                    if t is not None and t > 2 and reciente >= 1:
                        mojado = i
                    if t is not None and t <= REHIELO_T and 0 < i - mojado <= REHIELO_H:
                        f_m["rehielo"][dd][j] = True
                    niebla_run = niebla_run + 1 if (pr is not None and pr < PR_MIN and rel.hielo_por_niebla(t, rh_de(t, d))) else 0
                    if niebla_run >= NIEBLA_H:
                        f_m["niebla"][dd][j] = True
                    ve = rel.viento_efectivo(s, wd, wk)
                    if ve is not None and ve >= VENTISCA_KMH and reciente >= VENTISCA_CM:
                        vent_h[dd] += 1
                    nn = noche(iso)
                    if nn and s.get("cuenca") and t is not None:
                        b = tmin_cub.setdefault((nn, j), [t, i])
                        if t < b[0]:
                            tmin_cub[(nn, j)] = [t, i]
                for dd in dias:
                    f_m["ventisca"][dd][j] = vent_h[dd] >= VENTISCA_H
            for dd in dias:
                for k in fl:
                    fl[k][dd].append(f_m[k][dd])
                cm_alto[dd].append(cm_m[dd])
            por_noche = {}
            for (nn, j), (t, i0) in tmin_cub.items():
                n = celda_de[j]
                nub = [celdas[n]["cloud_cover"][m][k] for k in range(max(0, i0 - 6), i0 + 1)]
                nub = [x for x in nub if x is not None]
                w = celdas[n]["wind_speed_700hPa"][m][i0]
                rc = rel.cubeta_punto(mm[j], doc, t, sum(nub) / len(nub) if len(nub) >= 3 else None,
                                      None if w is None else w / 3.6)
                if rc.get("tmin_est") is not None:
                    por_noche[nn] = min(por_noche.get(nn, math.inf), rc["tmin_est"])
            for nn, v in por_noche.items():
                cub.setdefault(nn, []).append(v)
        sin_abrigo = sum(1 for s in mm if not s.get("abrigo_grados"))
        diario = {}
        for dd in dias:
            diario[dd] = {k: resumen_km(seg, fl[k][dd], unk, r) for k in fl}
            diario[dd]["nieve_punto_alto_cm_p10_p50_p90"] = (
                [pct(cm_alto[dd], .1), pct(cm_alto[dd], .5), pct(cm_alto[dd], .9)] if not unk[j_alto] else "UNKNOWN")
        arome = {}
        for j, s in enumerate(mm):
            dt = det.get((rid, j))
            if not dt or "hourly" not in dt:
                continue
            rr = rel.relleno_determinista(dt["hourly"], s["z"], dt.get("elevation"))
            for dd, v in (rr.get("dias") or {}).items():
                x = arome.setdefault(dd, {"km_nieve": 0.0, "km_con_dato": 0.0})
                k = seg[j] if j < len(seg) else 0.0
                x["km_con_dato"] += k
                x["km_nieve"] += k if v["nieve_cm"] >= 0.5 else 0.0
        out["carreteras"][rid] = {
            "nombre": r["nombre"], "km": round(sum(seg), 1), "punto_alto_m": mm[j_alto]["z"],
            "muestras_sin_columna_valida": sum(unk), "muestras_sin_abrigo": sin_abrigo,
            "tuneles": r.get("tuneles", []), "diario": diario,
            "cubeta_noches": ({nn: {"tmin_p50_p10": [pct(v, .5), pct(v, .1)],
                                    f"p_le_{CUBETA_FUERTE_C:g}": round(sum(x <= CUBETA_FUERTE_C for x in v) / len(v), 2)}
                               for nn, v in sorted(cub.items())} if cub else "NO_APLICA (sin muestras de cuenca con columna)"),
            "arome_dias_0_2": ({dd: {k: round(v, 1) for k, v in x.items()} for dd, x in sorted(arome.items())}
                               if arome else "UNKNOWN")}
    a.salida.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("ok", out["emitido_utc"], a.salida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
