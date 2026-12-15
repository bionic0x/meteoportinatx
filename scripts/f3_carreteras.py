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
3. Nieve acumulada en la muestra: precipitación × factor de relieve C (relieve residual; B si la muestra no tiene tabla
   residual) × relación nieve/agua según Tw (heurística de F3).
4. Ventisca: ≥ 3 h SEGUIDAS con viento a 700 hPa × k(abrigo de la muestra en ese rumbo) ≥ 60 km/h, T ≤ −2 °C en el
   tramo y ≥ 2 cm de nieve seca caídos en las 48 h previas desde el último mojado. Sin tabla de abrigo o sin viento:
   UNKNOWN (no «expuesta»). El viento de 700 hPa es de atmósfera libre: sobrestima en valle y no ve la canalización.
5. Rehielo: hasta 12 h después de lluvia, aguanieve o fusión (T > +2 °C con nieve reciente), con T ≤ −1 °C y cielo
   poco nuboso (≤ 50 %) o T ≤ −3 °C con cualquier nubosidad (HIPÓTESIS).
6. Hielo por niebla o escarcha: ≥ 3 h seguidas sin precipitación con T ≤ 0 °C y saturación sobre hielo o HR ≥ 95 %
   (`relieve_prevision.escarcha_o_niebla`, HIPÓTESIS). Con aire y no calzada: subestima la escarcha de cielo despejado.
7. Cubeta fría: mínima nocturna en cada muestra de fondo de cuenca con su propio CPI (`tmin_cubeta`), descontando la
   inversión que ya trae el perfil del miembro (superficie → 850 hPa). Solo noches completas (≥ 16 h).
Falta de dato (precipitación, viento, perfil) por miembro, muestra y día: UNKNOWN; con > 25 % de km sin dato la cifra
se publica como cota inferior. La fusión no baja la cota por debajo del suelo del perfil (`capa_m`).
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
REHIELO_T, REHIELO_H = -1.0, 12
REHIELO_T_CUBIERTO = -3.0     # con cielo cubierto (o nubosidad desconocida) hace falta más frío para rehelar
REHIELO_NUBES_MAX = 50.0      # % de nubosidad: por debajo, el enfriamiento radiativo de la calzada rehiela antes
CUBETA_FUERTE_C = -10.0
NIEBLA_H = 3
FRAC_UNK_MAX = 0.25          # más de un 25 % de km sin dato: la cifra se publica como cota inferior, no como valor
VENTISCA_T = -2.0            # nieve seca: T ≤ −2 °C en el tramo; la nieve mojada o rehelada no se transporta
NOCHE_H_MIN = 16             # como F3: una noche con menos horas no se publica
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


def resumen_km(seg, flags_por_miembro, unk, road, unk_por_miembro=None):
    """km p50/p90 de los tramos con alguna de sus dos muestras marcada, por el puerto y (si hay túnel) por el túnel.

    Un tramo es UNKNOWN para un miembro si cualquiera de sus dos extremos no tiene columna válida o le falta un dato
    ese día (precipitación, viento). Si la mediana de km UNKNOWN supera FRAC_UNK_MAX del total, las cifras pasan a
    `cota_inferior_*` y el valor principal es "UNKNOWN": nunca se publica 0 km por falta de datos."""
    mm = road["muestras"]
    total = sum(seg)
    um = unk_por_miembro or [[False] * len(mm) for _ in flags_por_miembro]
    if all(unk) or not flags_por_miembro:
        return {"p50_p90": "UNKNOWN", "p_algun_tramo": "UNKNOWN", "km_unknown": round(total, 1)}

    def km(fl, u, excluir):
        return sum(s for j, s in enumerate(seg)
                   if (fl[j] or fl[j + 1]) and not (unk[j] or unk[j + 1] or u[j] or u[j + 1])
                   and not (excluir and evitado(road, mm[j]["km"], mm[j + 1]["km"])))

    def km_unk(u):
        return sum(s for j, s in enumerate(seg) if unk[j] or unk[j + 1] or u[j] or u[j + 1])
    k_unk = pct([km_unk(u) for u in um], .5)
    parcial = total > 0 and k_unk / total > FRAC_UNK_MAX
    vals = [pct([km(f, u, False) for f, u in zip(flags_por_miembro, um)], .5),
            pct([km(f, u, False) for f, u in zip(flags_por_miembro, um)], .9)]
    p_alg = round(sum(any(f) for f in flags_por_miembro) / len(flags_por_miembro), 2)
    out = {"km_unknown": round(k_unk, 1)}
    if parcial:
        out.update({"p50_p90": "UNKNOWN", "cota_inferior_p50_p90": vals,
                    "p_algun_tramo": p_alg if p_alg > 0 else "UNKNOWN", "estado": "PARCIAL"})
    else:
        out.update({"p50_p90": vals, "p_algun_tramo": p_alg})
    if road.get("tuneles"):
        tv = [pct([km(f, u, True) for f, u in zip(flags_por_miembro, um)], .5),
              pct([km(f, u, True) for f, u in zip(flags_por_miembro, um)], .9)]
        out["por_tunel_p50_p90" if not parcial else "por_tunel_cota_inferior_p50_p90"] = tv
    return out


def km_arome(seg, cm_por_muestra, road, umbral_cm=0.5):
    """km de AROME con el criterio de `resumen_km`: un tramo tiene dato si sus dos extremos lo tienen y tiene nieve
    si además alguno de los dos llega al umbral. Se publica por el puerto y, si hay túnel, por el túnel. Con más de
    FRAC_UNK_MAX de km sin dato, `km_nieve` es "UNKNOWN" y la cifra pasa a `cota_inferior_km_nieve`."""
    mm = road["muestras"]
    out = {"km_nieve": 0.0, "km_con_dato": 0.0}
    tun = {"km_nieve_por_tunel": 0.0, "km_con_dato_por_tunel": 0.0}
    for j, k in enumerate(seg):
        a, b = cm_por_muestra.get(j), cm_por_muestra.get(j + 1)
        if a is None or b is None:
            continue
        nieve = max(a, b) >= umbral_cm
        out["km_con_dato"] += k
        out["km_nieve"] += k if nieve else 0.0
        if not evitado(road, mm[j]["km"], mm[j + 1]["km"]):
            tun["km_con_dato_por_tunel"] += k
            tun["km_nieve_por_tunel"] += k if nieve else 0.0
    if road.get("tuneles"):
        out.update(tun)
    out = {k: round(v, 1) for k, v in out.items()}
    total = sum(seg)
    if total > 0 and 1 - out["km_con_dato"] / total > FRAC_UNK_MAX:     # como resumen_km: nunca 0 km por falta de datos
        out["cota_inferior_km_nieve"] = out.pop("km_nieve")
        out["km_nieve"], out["estado"] = "UNKNOWN", "PARCIAL"
        if "km_nieve_por_tunel" in out:
            out["cota_inferior_km_nieve_por_tunel"] = out.pop("km_nieve_por_tunel")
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
                         "rehielo": (f"hasta {REHIELO_H} h tras agua: T ≤ {REHIELO_T} °C con nubosidad ≤ {REHIELO_NUBES_MAX:g} % "
                                     f"o T ≤ {REHIELO_T_CUBIERTO} °C (aire, no calzada; sin sal ni secado)"),
                         "niebla": f"≥ {NIEBLA_H} h sin precipitación con T ≤ 0 °C y saturación sobre hielo o HR ≥ {rel.NIEBLA_HR_MIN} %",
                         "ventisca_temperatura": f"T ≤ {VENTISCA_T} °C y nieve seca desde el último mojado; horas seguidas",
                         "unknown": f"> {int(FRAC_UNK_MAX * 100)} % de km sin dato → cota inferior",
                         "nieve": "factor de relieve C (residual; B sin tabla residual); relación nieve/agua de F3"},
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
        fu = {k: {dd: [] for dd in dias} for k in fl}            # muestras sin dato por miembro y día
        cm_alto = {dd: [] for dd in dias}
        cub, cub_estado = {}, set()
        j_alto = max(range(len(mm)), key=lambda j: mm[j]["z"])
        horas_noche = {}
        for x in tt:
            if noche(x):
                horas_noche[noche(x)] = horas_noche.get(noche(x), 0) + 1
        sin_factor = {dd: 0 for dd in dias}                        # por día: horas × miembro × muestra sin factor
        for m in range(nm):
            f_m = {k: {dd: [False] * len(mm) for dd in dias} for k in fl}
            u_m = {k: {dd: [False] * len(mm) for dd in dias} for k in fl}
            cm_m = {dd: 0.0 for dd in dias}
            cm_unk = {dd: False for dd in dias}
            tmin_cub = {}
            for j, s in enumerate(mm):
                n = celda_de[j]
                if n is None:
                    continue
                c = celdas[n]
                nieve_h, mojado, niebla_run = [], -999, 0
                vent_run, vent_max = 0, {dd: 0 for dd in dias}
                for i, iso in enumerate(tt):
                    dd = iso[:10]
                    pts = prof[n][m][i]
                    t, d = t_en(pts, s["z"])
                    pr_raw = c["precipitation"][m][i]
                    wd, wk = c["wind_direction_700hPa"][m][i], c["wind_speed_700hPa"][m][i]
                    if pr_raw is None:                       # sin precipitación conocida: nieve, niebla y ventisca UNKNOWN
                        for k in ("nieve", "niebla", "ventisca"):
                            u_m[k][dd][j] = True
                        if j == j_alto:
                            cm_unk[dd] = True
                    pr = max(0.0, pr_raw or 0.0)
                    cm_h = 0.0
                    if pr >= PR_MIN:
                        h = h0[n][m][i]
                        if h is None or t is None or wd is None or wk is None:
                            u_m["nieve"][dd][j] = True       # sin perfil o sin viento: ni cota efectiva ni realce
                            if j == j_alto:
                                cm_unk[dd] = True
                        else:
                            f = rel.factores(s, doc, wd, wk)
                            if h in (-math.inf, math.inf):
                                cota = h
                            else:
                                ce = oro.cota_efectiva(h - COTA_COPO_DESCENSO, pr,
                                                       oro.forzamiento(s, doc, wd, wk / 3.6), capa_m=max(0.0, h - c["zs"]))
                                cota = ce.get("cota_copo_efectiva_m")
                            if cota is None:
                                u_m["nieve"][dd][j] = True
                            elif s["z"] >= cota:
                                f_m["nieve"][dd][j] = True
                            tw = wet_bulb_psychro(t, d, pressure_hpa_at(s["z"]))
                            if tw <= 0.5:
                                fv = f.get("C") if f.get("C") is not None else f.get("B")  # C (relieve residual) si existe
                                if fv is None:                     # sin factor de relieve: bruto (×1), declarado
                                    sin_factor[dd] += 1
                                    fv = 1.0
                                cm_h = pr * fv * slr(tw) / 10.0
                            else:
                                mojado = i
                    nieve_h.append(cm_h)
                    if j == j_alto:
                        cm_m[dd] += cm_h
                    reciente = sum(nieve_h[max(0, i - 48):i + 1])
                    if t is not None and t > 2 and reciente >= 1:
                        mojado = i
                    nub = c["cloud_cover"][m][i]
                    despejado = nub is not None and nub <= REHIELO_NUBES_MAX
                    if t is not None and 0 < i - mojado <= REHIELO_H:
                        if t <= REHIELO_T_CUBIERTO or (t <= REHIELO_T and despejado):
                            f_m["rehielo"][dd][j] = True
                        elif t <= REHIELO_T and nub is None:
                            u_m["rehielo"][dd][j] = True               # depende de la nubosidad y no la hay: UNKNOWN
                    eo = rel.escarcha_o_niebla(t, d)
                    niebla_run = niebla_run + 1 if (pr_raw is not None and pr < PR_MIN and eo) else 0
                    if niebla_run >= NIEBLA_H:
                        f_m["niebla"][dd][j] = True
                    seca = sum(nieve_h[max(0, i - 48, mojado + 1):i + 1])     # nieve caída desde el último mojado
                    ve = rel.viento_efectivo(s, wd, wk)
                    if ve is None and seca >= VENTISCA_CM:
                        u_m["ventisca"][dd][j] = True                          # sin viento o sin abrigo: UNKNOWN
                    ok = ve is not None and ve >= VENTISCA_KMH and seca >= VENTISCA_CM and t is not None and t <= VENTISCA_T
                    vent_run = vent_run + 1 if ok else 0
                    vent_max[dd] = max(vent_max[dd], vent_run)
                    nn = noche(iso)
                    if nn and s.get("cuenca") and t is not None:
                        b = tmin_cub.setdefault((nn, j), [t, i])
                        if t < b[0]:
                            tmin_cub[(nn, j)] = [t, i]
                for dd in dias:
                    f_m["ventisca"][dd][j] = vent_max[dd] >= VENTISCA_H          # horas SEGUIDAS
            for dd in dias:
                for k in fl:
                    fl[k][dd].append(f_m[k][dd])
                    fu[k][dd].append(u_m[k][dd])
                if not cm_unk[dd]:
                    cm_alto[dd].append(cm_m[dd])
            por_noche = {}
            for (nn, j), (t, i0) in tmin_cub.items():
                if horas_noche.get(nn, 0) < NOCHE_H_MIN:
                    continue
                n = celda_de[j]
                nub = [celdas[n]["cloud_cover"][m][k] for k in range(max(0, i0 - 6), i0 + 1)]
                nub = [x for x in nub if x is not None]
                w = celdas[n]["wind_speed_700hPa"][m][i0]
                pts = prof[n][m][i0]
                inv = max(0.0, pts[1][1] - pts[0][1]) if len(pts) >= 2 else None   # inversión superficie → 850 hPa
                rc = rel.cubeta_punto(mm[j], doc, t, sum(nub) / len(nub) if len(nub) >= 3 else None,
                                      None if w is None else w / 3.6, inversion_modelo_c=inv)
                if rc.get("tmin_est") is not None:
                    por_noche[nn] = min(por_noche.get(nn, math.inf), rc["tmin_est"])
                    cub_estado.add(rc["estado"])
            for nn, v in por_noche.items():
                cub.setdefault(nn, []).append(v)
        sin_abrigo = sum(1 for s in mm if not s.get("abrigo_grados"))
        diario = {}
        for dd in dias:
            diario[dd] = {k: resumen_km(seg, fl[k][dd], unk, r, fu[k][dd]) for k in fl}
            ok = not unk[j_alto] and len(cm_alto[dd]) >= nm / 2      # menos de la mitad de miembros con dato: UNKNOWN
            diario[dd]["nieve_punto_alto_cm_p10_p50_p90"] = (
                [pct(cm_alto[dd], .1), pct(cm_alto[dd], .5), pct(cm_alto[dd], .9)] if ok else "UNKNOWN")
            if ok and len(cm_alto[dd]) < nm:
                diario[dd]["nieve_punto_alto_miembros"] = len(cm_alto[dd])
            if sin_factor[dd]:
                diario[dd]["nieve_horas_miembro_muestra_sin_factor_relieve"] = sin_factor[dd]
        cm_arome = {}                                              # día → {muestra: cm} (solo con dato)
        for j, s in enumerate(mm):
            dt = det.get((rid, j))
            if not dt or "hourly" not in dt:
                continue
            rr = rel.relleno_determinista(dt["hourly"], s["z"], dt.get("elevation"))
            for dd, v in (rr.get("dias") or {}).items():
                if isinstance(v["nieve_cm"], (int, float)):        # sin precipitación o Tw conocida: no es dato
                    cm_arome.setdefault(dd, {})[j] = v["nieve_cm"]
        arome = {dd: km_arome(seg, cmj, r) for dd, cmj in cm_arome.items()}
        out["carreteras"][rid] = {
            "nombre": r["nombre"], "km": round(sum(seg), 1), "punto_alto_m": mm[j_alto]["z"],
            "muestras_sin_columna_valida": sum(unk), "muestras_sin_abrigo": sin_abrigo,
            "tuneles": r.get("tuneles", []), "diario": diario,
            "cubeta_noches": ({nn: {"tmin_p50_p10": [pct(v, .5), pct(v, .1)], "miembros": len(v),
                                    "estado": "/".join(sorted(cub_estado)) or "UNKNOWN",
                                    f"p_le_{CUBETA_FUERTE_C:g}": round(sum(x <= CUBETA_FUERTE_C for x in v) / len(v), 2)}
                               for nn, v in sorted(cub.items())} if cub else "NO_APLICA (sin muestras de cuenca con columna)"),
            "arome_dias_0_2": dict(sorted(arome.items())) if arome else "UNKNOWN"}
    a.salida.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("ok", out["emitido_utc"], a.salida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
