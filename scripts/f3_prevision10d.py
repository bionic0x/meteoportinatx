#!/usr/bin/env python3
"""Previsión experimental a 10 días para las nueve estaciones (F3). En sombra; no es un aviso oficial.

Fuente principal: ECMWF IFS ENS 0,25° (51 miembros) vía Open-Meteo, con elevation=nan (superficie real del modelo)
y niveles de 850/700 hPa. Contraste de precipitación: GEFS 0,25° (31) e ICON-EU-EPS (40, ~5,5 días).

Por estación, cota (1.700/2.000/2.300/2.600 m), miembro y hora:
- T y Td en la cota interpolando en altura dentro del perfil del miembro (2 m sobre la superficie del modelo,
  850 y 700 hPa con su altura geopotencial). **Motor experimental.** Sin extrapolar fuera del perfil.
- **Motor operacional de referencia:** la misma T a 2 m llevada a la cota con −6,5 °C/km (gradiente fijo) y la
  misma humedad relativa. Permite comparar los dos motores con los mismos datos.
- Tw psicrométrica a la presión de la cota.
- Nieve en la cota: precipitación del miembro con Tw ≤ +0,5 °C, convertida con una relación nieve/agua según Tw
  (≤−5: 12; −5…−2: 10; −2…0: 7; 0…+0,5: 5). Heurística declarada, sin calibrar.
- Lluvia sobre nieve: precipitación con Tw > +1 °C.
- Cota sin ninguna hora con perfil (bajo la superficie del modelo): nieve, lluvia y grados-hora = "UNKNOWN", no 0.
Relieve (`src/relieve_prevision.py`, EXPERIMENTAL): cada estación se calcula en su punto `est_*` de
`pirineo_orografia.json` (no en una coordenada genérica) y en sus cotas publicadas (base, mitad y techo) además de las
fijas. La nieve se publica sin ajuste (bruto) y con dos variantes de relieve por miembro y hora, con el viento a
700 hPa del propio miembro: A (realce de Smith–Barstad, ≥ 1) y B (A con reducción 0,7 en sombra). Viento en la cima
de referencia y en la base, reducido por el abrigo del relieve. Variante C: como B, con el forzamiento sobre el relieve
residual (DEM − orografía del modelo), que no repite el relieve que el ensemble ya resuelve; es la recomendada. Si el
nodo del ensemble queda tras una barrera de relieve ≥ 300 m, A y B se marcan no fiables. Contraste con el cociente de
precipitación de AROME entre el punto y el nodo en los días 0–2. Para las cotas bajo la superficie del ensemble, en los
días 0–2, relleno determinista con AROME-France HD (1,3 km) si su superficie está a ≤ 150 m. Cubeta fría nocturna en
las bases candidatas del Capcir (EN_CONTRASTE). Coeficientes sin calibrar (HIPÓTESIS).
Ventana de innivación: noche (17–09 UTC) con ≥ 4 h seguidas de Tw ≤ −2 °C (y ≤ −4 °C). Probabilidad = fracción
de miembros: es una frecuencia del ensemble, no una probabilidad calibrada.
"""
import hashlib
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "src"))
from weather_core import pressure_hpa_at, wet_bulb_psychro  # noqa: E402
import pirineo_fase as fase  # noqa: E402  (glaciación de la nube y fase de la precipitación, EXPERIMENTAL)
import pirineo_orografia as oro  # noqa: E402
import relieve_prevision as rel  # noqa: E402

EST = {"masella": ("Masella", 42.3440, 1.9013), "la-molina": ("La Molina", 42.3269, 1.9420),
       "grandvalira": ("Grandvalira", 42.5454, 1.6766), "ordino-arcalis": ("Ordino Arcalís", 42.6283, 1.4879),
       "pal-arinsal": ("Pal Arinsal", 42.5493, 1.4650), "font-romeu": ("Font-Romeu", 42.5315, 2.0292),
       "les-angles": ("Les Angles", 42.5714, 2.0564), "formigueres": ("Formiguères", 42.6245, 2.0515),
       "porte-puymorens": ("Porté-Puymorens", 42.5493, 1.7943)}
# Punto de relieve (`pirineo_orografia.json`) de cada estación: sus coordenadas y cotas sustituyen a las de EST
PUNTO_RELIEVE = {"masella": "est_masella", "la-molina": "est_la_molina", "grandvalira": "est_gv_pas",
                 "grandvalira-soldeu": "est_gv_soldeu", "ordino-arcalis": "est_arcalis", "pal-arinsal": "est_pal_arinsal",
                 "font-romeu": "est_font_romeu", "pyrenees2000": "est_pyrenees2000", "les-angles": "est_les_angles",
                 "formigueres": "est_formigueres", "porte-puymorens": "est_porte"}
EST.update({"grandvalira-soldeu": ("Grandvalira – Soldeu / El Tarter", 42.5795, 1.6536),
            "pyrenees2000": ("Pyrénées 2000 (Bolquère)", 42.497, 2.072)})
COTAS = [1700, 2000, 2300, 2600]
DIA_UTC = range(8, 16)   # 09–17 h CET: horario de remontes
URL_DET = "https://api.open-meteo.com/v1/forecast?"
RELLENO_MODELO = "meteofrance_arome_france_hd"
URL = "https://ensemble-api.open-meteo.com/v1/ensemble?"


def dato(serie, m, i):
    """serie[m][i] o None: si la API no sirvió la variable (p. ej. un nivel de presión), es UNKNOWN, no un error."""
    try:
        return serie[m][i]
    except (IndexError, TypeError):
        return None


def get(q, url=URL):
    for i in range(5):
        try:
            with urllib.request.urlopen(url + urllib.parse.urlencode(q), timeout=180) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(6 * (i + 1))
    raise err


def td(t, hr):
    if t is None or hr is None or hr <= 0:
        return None
    g = math.log(min(hr, 100) / 100) + 17.62 * t / (243.12 + t)
    return 243.12 * g / (17.62 - g)


def miembros(h, var):
    ks = [k for k in h if k == var or k.startswith(var + "_member")]
    return [h[k] for k in sorted(ks)]


def perfil_en_cota(z_sup, t2, td2, niv, z):
    pts = [(z_sup + 2, t2, td2)] if None not in (z_sup, t2, td2) else []
    for zz, t, hr in niv:
        d = td(t, hr)
        if None not in (zz, t, d) and (not pts or zz > pts[0][0]):
            pts.append((zz, t, d))
    pts.sort()
    if not pts or z < pts[0][0] - 2 or z > pts[-1][0]:
        return None, None  # bajo la superficie del modelo o sobre el perfil: UNKNOWN
    if z <= pts[0][0]:
        return pts[0][1], pts[0][2]
    for (za, ta, da), (zb, tb, db) in zip(pts, pts[1:]):
        if za <= z <= zb:
            w = (z - za) / (zb - za) if zb > za else 0
            return ta + w * (tb - ta), da + w * (db - da)
    return None, None


FRAC_PR_MIN, FRAC_MM_MIN = 0.1, 0.5   # mm/h mínimos para contar la hora; mm/día mínimos por miembro para dar fracción
ENGELANTE = ("lluvia_engelante", "llovizna_engelante", "hielo_granulado_posible")


def nodos_miembro(zs, t2, rh2, niveles):
    """Columna de un miembro en una hora para pirineo_fase: superficie del modelo + niveles [(p, z, T, HR)] con Tw.

    Como en el motor Pirineo, un nivel sin T, HR o altura se descarta (no se inventa)."""
    lev = []
    if None not in (zs, t2, rh2):
        p = pressure_hpa_at(zs)
        lev.append({"p": p, "z": zs, "T": t2, "RH": rh2, "sfc": True, "Tw": wet_bulb_psychro(t2, td(t2, rh2), p)})
    for p, z, t, rh in niveles:
        if None in (z, t, rh) or zs is None or z <= zs + 10:
            continue
        lev.append({"p": p, "z": z, "T": t, "RH": rh, "Tw": wet_bulb_psychro(t, td(t, rh), p)})
    return fase.columna(lev)


def slr(tw):
    return 12 if tw <= -5 else 10 if tw <= -2 else 7 if tw <= 0 else 5


def noche(iso):
    dt = datetime.fromisoformat(iso)
    if dt.hour >= 17:
        return dt.date().isoformat()
    if dt.hour < 9:
        return (dt.date() - timedelta(days=1)).isoformat()
    return None


def racha_max(flags):
    best = cur = 0
    for f in flags:
        cur = cur + 1 if f else 0
        best = max(best, cur)
    return best


def pct(vals, q):
    v = sorted(x for x in vals if x is not None)
    if not v:
        return None
    k = (len(v) - 1) * q
    lo, hi = int(math.floor(k)), int(math.ceil(k))
    return round(v[lo] + (v[hi] - v[lo]) * (k - lo), 1)


def hora_cubierta(tw, pr):
    """Una hora cuenta como cubierta solo si hay Tw en la cota y precipitación del miembro: si falta
    cualquiera, nieve y lluvia no pueden sumarse y la hora no puede pasar por un cero."""
    return tw is not None and pr is not None


def cobertura(por_m, dias):
    """Fracción de horas-miembro con perfil válido en la cota (Tw calculable) para esos días."""
    val = sum(pm["cub"].get(d, [0, 0])[0] for pm in por_m for d in dias)
    tot = sum(pm["cub"].get(d, [0, 0])[1] for pm in por_m for d in dias)
    return val / tot if tot else 0.0


def resumen_cota(por_m, dias, nm):
    """Nieve, lluvia y grados-hora por día y a 10 días. UNKNOWN no es cero: si la cota no tiene ninguna hora
    con perfil (p. ej. queda bajo la superficie del modelo), el valor es "UNKNOWN" y no 0. Con cobertura
    parcial se publica `cobertura_perfil` y las cifras son una cota inferior: las horas sin perfil y los días
    UNKNOWN suman 0 en el total a 10 días. Esquema: cada día es un dict o el texto "UNKNOWN" (como en
    `ventanas_noche`); los campos a 10 días son una lista o número, o "UNKNOWN". Comprobar el tipo antes de indexar."""
    diario = {}
    for day in dias:
        cv = cobertura(por_m, [day])
        if cv == 0:
            diario[day] = "UNKNOWN"
            continue
        nv = [pm["nieve"].get(day, 0.0) for pm in por_m]
        ll = [pm["lluvia"].get(day, 0.0) for pm in por_m]
        dh = [pm["degh"].get(day, 0.0) for pm in por_m]
        npb = [pm.get("nieve_prob", {}).get(day, 0.0) for pm in por_m]
        sh = [pm.get("sin_hielo", {}).get(day, 0.0) for pm in por_m]
        eg = [pm.get("engel", {}).get(day, 0.0) for pm in por_m]
        ep = [pm.get("engel_pos", {}).get(day, 0.0) for pm in por_m]
        es = [pm.get("engel_sub", {}).get(day, 0.0) for pm in por_m]
        # fracción de la precipitación que cae con Tw ≤ 0,5 °C en esta cota (mediana y p10–p90 de los miembros con ≥ FRAC_MM_MIN mm).
        # Mínimo de miembros max(3, 20 %): HIPÓTESIS (arbitrario). Base distinta de nieve_cm: incluye mm con glaciación «improbable»
        # y no distingue Tw 0,5–1,0 °C ni horas con pr < FRAC_PR_MIN
        fr = [pm["pr_nv"].get(day, 0.0) / pm["pr_tot"][day] for pm in por_m
              if "pr_tot" in pm and pm["pr_tot"].get(day, 0.0) >= FRAC_MM_MIN]
        frac = ({"pct_p10_p50_p90": [pct([x * 100 for x in fr], q) for q in (.1, .5, .9)], "miembros": len(fr)}
                if len(fr) >= max(3, nm // 5) else "sin_precipitacion_suficiente")
        diario[day] = {"nieve_cm_p10_p50_p90": [pct(nv, .1), pct(nv, .5), pct(nv, .9)],
                       "nieve_cm_solo_glaciacion_probable_p10_p50_p90": [pct(npb, .1), pct(npb, .5), pct(npb, .9)],
                       "mm_sin_hielo_p50_p90": [pct(sh, .5), pct(sh, .9)],
                       "mm_engelante_p50_p90": [pct(eg, .5), pct(eg, .9)],
                       "p_engelante_segun_modelo": round(sum(x > 0 for x in eg) / nm, 2),
                       "p_engelante_subenfriada_sin_capa_calida": round(sum(x > 0 for x in es) / nm, 2),
                       "mm_engelante_subenfriada_p50_p90": [pct(es, .5), pct(es, .9)],
                       "fraccion_precip_como_nieve": frac,
                       "p_engelante_posible": round(sum(x > 0 or y > 0 or z > 0 for x, y, z in zip(eg, ep, es)) / nm, 2),
                       "p_nieve_ge5cm": round(sum(x >= 5 for x in nv) / nm, 2),
                       "p_nieve_ge15cm": round(sum(x >= 15 for x in nv) / nm, 2),
                       "p_lluvia_ge2mm": round(sum(x >= 2 for x in ll) / nm, 2),
                       "grados_hora_sobre0_mediana": pct(dh, .5)}
        for var in ("A", "B", "C"):       # variantes de relieve (aditivas: un resumen sin ellas sigue valiendo)
            vv = [pm[f"nieve_{var}"].get(day, 0.0) for pm in por_m if f"nieve_{var}" in pm]
            if not any(pm.get("relieve_disponible") or f"nieve_{var}" in pm for pm in por_m):
                continue
            if len(vv) >= max(1, nm / 2):  # miembros sin factor en alguna hora con nieve: fuera (no cuentan como 0)
                diario[day][f"nieve_cm_relieve_{var}_p10_p50_p90"] = [pct(vv, .1), pct(vv, .5), pct(vv, .9)]
                if len(vv) < nm:
                    diario[day][f"miembros_relieve_{var}"] = len(vv)
            else:
                diario[day][f"nieve_cm_relieve_{var}_p10_p50_p90"] = "UNKNOWN"
        if cv < 1:
            diario[day]["cobertura_perfil"] = math.floor(cv * 100) / 100  # 0,998 se publica como 0,99, no como 1
    cv = cobertura(por_m, dias)
    if cv == 0:
        return diario, {"nieve_10d_cm_p10_p50_p90": "UNKNOWN", "p_nieve_10d_ge10cm": "UNKNOWN",
                        "p_nieve_10d_ge30cm": "UNKNOWN"}
    tot = [sum(pm["nieve"].values()) for pm in por_m]
    total = {"nieve_10d_cm_p10_p50_p90": [pct(tot, .1), pct(tot, .5), pct(tot, .9)],
             "p_nieve_10d_ge10cm": round(sum(x >= 10 for x in tot) / nm, 2),
             "p_nieve_10d_ge30cm": round(sum(x >= 30 for x in tot) / nm, 2)}
    for var in ("A", "B", "C"):
        if not any(pm.get("relieve_disponible") or f"nieve_{var}" in pm for pm in por_m):
            continue
        tv = [sum(pm[f"nieve_{var}"].values()) for pm in por_m if f"nieve_{var}" in pm]
        if len(tv) >= max(1, nm / 2):
            total[f"nieve_10d_cm_relieve_{var}_p10_p50_p90"] = [pct(tv, .1), pct(tv, .5), pct(tv, .9)]
            total[f"p_nieve_10d_ge30cm_relieve_{var}"] = round(sum(x >= 30 for x in tv) / len(tv), 2)
            if len(tv) < nm:
                total[f"miembros_relieve_{var}"] = len(tv)
        else:
            total[f"nieve_10d_cm_relieve_{var}_p10_p50_p90"] = "UNKNOWN"
    if cv < 1:
        total["cobertura_perfil"] = math.floor(cv * 100) / 100  # 0,998 se publica como 0,99, no como 1
    return diario, total


def coordenadas(doc):
    """(lat, lon, punto de relieve) por estación: el punto `est_*` si existe; si no, la coordenada de EST."""
    out = {}
    for slug, (_, la, lo) in EST.items():
        s = (doc or {}).get("puntos", {}).get(PUNTO_RELIEVE.get(slug, ""))
        out[slug] = (s["lat"], s["lon"], s) if s else (la, lo, None)
    return out


def cotas_estacion(sample):
    """Base, mitad y techo publicados del punto de estación; {} si no constan."""
    if not sample or sample.get("base_m") is None or sample.get("techo_m") is None:
        return {}
    b, t = sample["base_m"], sample["techo_m"]
    return {"base": b, "media": round((b + t) / 2), "techo": t}


def cima_de(doc, sample_id):
    """Punto de cima para el viento de la estación (tabla `cima_de_estacion`), o None."""
    cid = (doc or {}).get("cima_de_estacion", {}).get(sample_id)
    return (doc.get("cimas", {}).get(cid) or doc.get("puntos", {}).get(cid)) if cid else None


def viento_diario(dias, tiempos, W70, D70, nm, cima, base):
    """Por día: fracción de miembros con ≥ 3 h diurnas de viento a 700 hPa ≥ 60 y ≥ 90 km/h en la cima (con su
    abrigo) y ≥ 60 km/h en la base (con el abrigo del punto de estación). Sin tabla de abrigo: UNKNOWN.
    Un miembro con alguna hora diurna sin viento o sin dirección queda fuera ese día (no cuenta como calma); con
    menos de la mitad de miembros válidos, el día es UNKNOWN. Se publica el número de miembros usados."""
    out = {}
    for day in dias:
        idx = [i for i, x in enumerate(tiempos) if x[:10] == day and int(x[11:13]) in DIA_UTC]
        if not idx:
            continue
        c60 = c90 = b60 = n = 0
        for m in range(nm):
            if any(dato(W70, m, i) is None or dato(D70, m, i) is None for i in idx):
                continue
            n += 1
            hc60 = hc90 = hb60 = 0
            for i in idx:
                w, dd = W70[m][i], D70[m][i]
                vc = rel.viento_efectivo(cima, dd, w)
                vb = rel.viento_efectivo(base, dd, w)
                hc60 += vc is not None and vc >= 60
                hc90 += vc is not None and vc >= 90
                hb60 += vb is not None and vb >= 60
            c60 += hc60 >= 3
            c90 += hc90 >= 3
            b60 += hb60 >= 3
        if n < max(1, nm / 2):
            out[day] = {"p_cima_3h_ge60kmh": "UNKNOWN", "p_cima_3h_ge90kmh": "UNKNOWN",
                        "p_base_3h_ge60kmh_con_abrigo": "UNKNOWN", "miembros": n}
            continue
        out[day] = {"p_cima_3h_ge60kmh": round(c60 / n, 2) if cima else "UNKNOWN",
                    "p_cima_3h_ge90kmh": round(c90 / n, 2) if cima else "UNKNOWN",
                    "p_base_3h_ge60kmh_con_abrigo": round(b60 / n, 2) if base and base.get("abrigo_grados") else "UNKNOWN",
                    "miembros": n}
    return out


def cubeta_noches(sample, doc, tiempos, T2, CC, W70, nm, T85=None, zs=None):
    """Mínima nocturna de cubeta en la base: T a 2 m en la superficie del modelo menos el descenso de cubeta, del que
    se descuenta la inversión que el miembro ya trae entre la superficie y 850 hPa. Si la base queda por debajo de la
    superficie del modelo, el resultado va «anclado» a esa superficie (`anclada_a_superficie_m`, `dz_base_m`)."""
    if not sample or not (sample.get("cubeta_candidata") or sample.get("cubeta_calibrable")):
        return "NO_APLICA"
    res = {}
    for n in sorted({noche(x) for x in tiempos if noche(x)}):
        idx = [i for i, x in enumerate(tiempos) if noche(x) == n]
        if len(idx) < 16:
            continue
        est, crudo, estado = [], [], None
        for m in range(nm):
            ts = [(T2[m][i], i) for i in idx if T2[m][i] is not None]
            if not ts:
                continue
            tmin, i0 = min(ts)
            crudo.append(tmin)
            nub = [dato(CC, m, k) for k in range(max(0, i0 - 6), i0 + 1)]
            nub = [x for x in nub if x is not None]
            w = dato(W70, m, i0)
            t85 = dato(T85, m, i0) if T85 is not None else None
            inv = max(0.0, t85 - tmin) if t85 is not None else None
            r = rel.cubeta_punto(sample, doc, tmin, sum(nub) / len(nub) if len(nub) >= 3 else None,
                                 None if w is None else w / 3.6, inversion_modelo_c=inv)
            if r.get("tmin_est") is not None:
                est.append(r["tmin_est"])
                estado = r["estado"]
        res[n] = ({"tmin_cubeta_p50_p10": [pct(est, .5), pct(est, .1)], "tmin_modelo_p50": pct(crudo, .5),
                   "estado": estado, "miembros": len(est)} if est else "UNKNOWN")
    base = sample.get("base_m")
    if res and zs is not None and base is not None and base < zs:
        return {"anclada_a_superficie_m": zs, "dz_base_m": round(base - zs), "noches": res,
                "nota": "base bajo la superficie del modelo: la mínima es la de la superficie, corregida solo por cubeta"}
    return res


def publicada(cotas, var):
    """True si la variante tiene algún resumen diario publicado (lista), no solo UNKNOWN."""
    return any(isinstance(dd, dict) and isinstance(dd.get(f"nieve_cm_relieve_{var}_p10_p50_p90"), list)
               for c in (cotas or {}).values() if isinstance(c, dict) for dd in (c.get("diario") or {}).values())


def recomendada(cotas, hay_residual):
    """C si hay tabla residual y C se publica; si no, B si se publica; si ninguna, UNKNOWN."""
    if hay_residual and publicada(cotas, "C"):
        return "C"
    return "B" if publicada(cotas, "B") else "UNKNOWN"


def contraste_arome(dt_punto, dt_nodo, cotas, cest):
    """Días 0–2: cociente de precipitación AROME (1,3 km) entre el punto de la estación y el nodo del ensemble, frente
    al factor efectivo de cada variante en el techo (mediana de nieve de la variante / mediana sin ajuste).
    Es un contraste independiente del relieve lineal, no una verdad: AROME también es un modelo."""
    if not dt_punto or not dt_nodo or "hourly" not in dt_punto or "hourly" not in dt_nodo:
        return "UNKNOWN"

    def diaria(dt):
        out = {}
        for t, p in zip(dt["hourly"]["time"], dt["hourly"].get("precipitation") or []):
            d = out.setdefault(t[:10], [0.0, 0])
            if p is None:
                d[1] += 1
            else:
                d[0] += p
        return {k: (None if v[1] else v[0]) for k, v in out.items()}
    pp, pn = diaria(dt_punto), diaria(dt_nodo)
    techo = (cotas.get(str(cest.get("techo"))) or {}).get("diario", {}) if cest else {}
    res = {}
    for day in sorted(pp):
        a, b = pp.get(day), pn.get(day)
        cociente = round(a / b, 2) if a is not None and b is not None and b >= 1.0 else "UNKNOWN"
        f = {}
        dd = techo.get(day)
        if isinstance(dd, dict):
            # Un resumen puede ser el texto "UNKNOWN" (menos de la mitad de miembros con factor): no es una lista
            bq = dd.get("nieve_cm_p10_p50_p90")
            base = bq[1] if isinstance(bq, list) and len(bq) == 3 else None
            for v in ("A", "B", "C"):
                q = dd.get(f"nieve_cm_relieve_{v}_p10_p50_p90")
                ok = isinstance(q, list) and len(q) == 3 and q[1] is not None and base
                f[f"factor_{v}"] = round(q[1] / base, 2) if ok else "UNKNOWN"
        res[day] = {"precip_arome_punto_mm": None if a is None else round(a, 1),
                    "precip_arome_nodo_mm": None if b is None else round(b, 1), "cociente_arome": cociente, **f}
    return res


def main():
    doc = oro.load()
    coord = coordenadas(doc)
    lat = ",".join(str(v[0]) for v in coord.values())
    lon = ",".join(str(v[1]) for v in coord.values())
    emitido = datetime.now(timezone.utc).isoformat(timespec="minutes")
    hv = ("temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,wind_gusts_10m,"
          "temperature_850hPa,relative_humidity_850hPa,geopotential_height_850hPa,"
          "temperature_700hPa,relative_humidity_700hPa,geopotential_height_700hPa,wind_speed_700hPa,wind_direction_700hPa,"
          "temperature_600hPa,relative_humidity_600hPa,geopotential_height_600hPa,"
          "temperature_500hPa,relative_humidity_500hPa,geopotential_height_500hPa,cloud_cover")
    q_ens = {"latitude": lat, "longitude": lon, "elevation": ",".join("nan" for _ in EST), "models": "ecmwf_ifs025",
             "hourly": hv, "forecast_days": 10, "timezone": "GMT"}
    try:
        ens = get(q_ens)
    except Exception:  # noqa: BLE001  los niveles 600/500 hPa son opcionales: sin ellos la glaciación queda UNKNOWN
        q_ens["hourly"] = hv.split(",temperature_600hPa")[0] + ",cloud_cover"
        ens = get(q_ens)
    gefs = get({"latitude": lat, "longitude": lon, "elevation": ",".join("nan" for _ in EST), "models": "gfs025",
                "hourly": "precipitation", "forecast_days": 10, "timezone": "GMT"})
    icon = get({"latitude": lat, "longitude": lon, "elevation": ",".join("nan" for _ in EST), "models": "icon_eu_eps",
                "hourly": "precipitation", "forecast_days": 10, "timezone": "GMT"})
    try:   # relleno determinista días 0–2 para cotas bajo la superficie del ensemble (opcional)
        det = get({"latitude": lat, "longitude": lon, "elevation": ",".join("nan" for _ in EST), "models": RELLENO_MODELO,
                   "hourly": "temperature_2m,relative_humidity_2m,precipitation", "forecast_days": 3, "timezone": "GMT"},
                  url=URL_DET)
        det = det if isinstance(det, list) else [det]
    except Exception:  # noqa: BLE001  sin relleno: las cotas bajo la superficie siguen UNKNOWN
        det = [None] * len(EST)
    ens = ens if isinstance(ens, list) else [ens]
    try:   # AROME en el nodo que usó el ensemble, para el contraste de relieve de los días 0–2
        nod = [(e.get("latitude"), e.get("longitude")) for e in ens]
        dn = get({"latitude": ",".join(str(x[0]) for x in nod), "longitude": ",".join(str(x[1]) for x in nod),
                  "elevation": ",".join("nan" for _ in nod), "models": RELLENO_MODELO, "hourly": "precipitation",
                  "forecast_days": 3, "timezone": "GMT"}, url=URL_DET)
        dtn = dict(zip(EST, dn if isinstance(dn, list) else [dn]))
    except Exception:  # noqa: BLE001  sin contraste: UNKNOWN
        dtn = {}
    gefs = gefs if isinstance(gefs, list) else [gefs]
    icon = icon if isinstance(icon, list) else [icon]
    out = {"emitido_utc": emitido, "clase": "EXPERIMENTAL (sombra) — no es aviso oficial",
           "fuente": "Open-Meteo: ECMWF IFS ENS 0,25° (51), GEFS 0,25° (31), ICON-EU-EPS (40)",
           "cotas_m": COTAS, "relieve": {"modulo": f"relieve_prevision {rel.VERSION}",
                                          "variantes": {"bruto": "modelo sin ajuste",
                                                        "A": "realce de Smith–Barstad (≥ 1)",
                                                        "B": f"A con {rel.SOMBRA_FACTOR} en sombra (U700 ≥ {rel.SOMBRA_U_MIN_MS} m/s)"},
                                          "k_abrigo": rel.K_ABRIGO, "relleno": RELLENO_MODELO,
                                          "nota": "coeficientes sin calibrar (HIPÓTESIS); no es aviso oficial"},
           "estaciones": {}}
    crudo = hashlib.sha256(json.dumps([ens, gefs, icon], sort_keys=True).encode()).hexdigest()
    out["sha256_respuestas"] = crudo
    for (slug, (nombre, _, _)), d, g, ic, dt in zip(EST.items(), ens, gefs, icon, det):
        h, tiempos = d["hourly"], d["hourly"]["time"]
        zs = d.get("elevation")
        sample = coord[slug][2]
        cima = cima_de(doc, PUNTO_RELIEVE.get(slug))
        cest = cotas_estacion(sample)
        T2, RH2, PR = miembros(h, "temperature_2m"), miembros(h, "relative_humidity_2m"), miembros(h, "precipitation")
        T85, R85, Z85 = miembros(h, "temperature_850hPa"), miembros(h, "relative_humidity_850hPa"), miembros(h, "geopotential_height_850hPa")
        T70, R70, Z70 = miembros(h, "temperature_700hPa"), miembros(h, "relative_humidity_700hPa"), miembros(h, "geopotential_height_700hPa")
        W70, D70, G10 = miembros(h, "wind_speed_700hPa"), miembros(h, "wind_direction_700hPa"), miembros(h, "wind_gusts_10m")
        T60, R60, Z60 = miembros(h, "temperature_600hPa"), miembros(h, "relative_humidity_600hPa"), miembros(h, "geopotential_height_600hPa")
        T50, R50, Z50 = miembros(h, "temperature_500hPa"), miembros(h, "relative_humidity_500hPa"), miembros(h, "geopotential_height_500hPa")
        cache_fase = {}      # (miembro, hora) → (columna, nube, glaciación): se calcula una vez y vale para todas las cotas
        cache_rel = {}       # (miembro, hora) → (A, B): factores de relieve con el viento a 700 hPa del miembro

        def relieve_hora(m, i):
            if (m, i) not in cache_rel:
                f = rel.factores(sample, doc, D70[m][i], W70[m][i]) if sample and doc else {"A": None, "B": None, "C": None}
                cache_rel[(m, i)] = (f["A"], f["B"], f.get("C"))
            return cache_rel[(m, i)]
        CC = miembros(h, "cloud_cover")

        def columna_hora(m, i, pr):
            if (m, i) not in cache_fase:
                nodos = nodos_miembro(zs, T2[m][i], RH2[m][i],
                                      [(850, Z85[m][i], T85[m][i], R85[m][i]), (700, Z70[m][i], T70[m][i], R70[m][i]),
                                       (600, dato(Z60, m, i), dato(T60, m, i), dato(R60, m, i)),
                                       (500, dato(Z50, m, i), dato(T50, m, i), dato(R50, m, i))])
                cap = fase.capas_nubosas(nodos) if nodos else None
                cache_fase[(m, i)] = (nodos, cap, fase.glaciacion(cap, pr))
            return cache_fase[(m, i)]
        nm = len(T2)
        res = {"nombre": nombre, "punto_relieve": PUNTO_RELIEVE.get(slug) if sample else None,
               "coordenadas": [coord[slug][0], coord[slug][1]], "superficie_modelo_m": zs, "miembros_ecmwf": nm,
               "cotas_estacion": cest, "cotas": {}}
        dias = sorted({t[:10] for t in tiempos})
        for z in sorted(set(COTAS) | set(cest.values())):
            p_hpa = pressure_hpa_at(z)
            por_m = []  # por miembro: dict noche->(racha-2, racha-4, racha-2 fijo), dia->nieve, lluvia, deg-h
            for m in range(nm):
                tw_e, tw_f, nieve, lluvia, degh, cub = [], [], {}, {}, {}, {}
                nieve_a, nieve_b, nieve_c = {}, {}, {}
                var_ok = {"A": True, "B": True, "C": True}      # una hora con nieve sin factor invalida la variante del miembro
                nieve_prob, sin_hielo, engel, engel_pos, engel_sub = {}, {}, {}, {}, {}
                pr_tot, pr_nv = {}, {}      # mm con precipitación ≥ FRAC_PR_MIN y mm de ellos con Tw ≤ 0,5 (fracción de nieve)
                for i, iso in enumerate(tiempos):
                    niv = [(Z85[m][i], T85[m][i], R85[m][i]), (Z70[m][i], T70[m][i], R70[m][i])]
                    t, dd = perfil_en_cota(zs, T2[m][i], td(T2[m][i], RH2[m][i]), niv, z)
                    tw = wet_bulb_psychro(t, dd, p_hpa) if t is not None else None
                    tw_e.append(tw)
                    tf = T2[m][i] - 0.0065 * (z - zs) if T2[m][i] is not None else None
                    dfx = td(tf, RH2[m][i]) if tf is not None else None
                    tw_f.append(wet_bulb_psychro(tf, dfx, p_hpa) if dfx is not None else None)
                    day = iso[:10]
                    pr = PR[m][i]
                    if pr is not None and pr < 0:
                        pr = 0.0      # el ensemble trae −0,03 mm/h de ruido numérico: no es nieve negativa
                    c = cub.setdefault(day, [0, 0])  # [horas con perfil, horas totales]
                    c[1] += 1
                    c[0] += hora_cubierta(tw, pr)
                    if tw is not None and pr is not None:
                        if pr >= FRAC_PR_MIN:
                            pr_tot[day] = pr_tot.get(day, 0) + pr
                            if tw <= 0.5:
                                pr_nv[day] = pr_nv.get(day, 0) + pr
                        gl = columna_hora(m, i, pr)[2]["estado"] if pr >= fase.PR_MIN else None
                        if tw <= 0.5 and gl == "improbable":
                            sin_hielo[day] = sin_hielo.get(day, 0) + pr        # nube sin hielo: no cuenta como nieve (mm)
                        elif tw <= 0.5:
                            nieve[day] = nieve.get(day, 0) + pr * slr(tw) / 10.0  # cm
                            fa, fb, fc = relieve_hora(m, i)
                            for var, fx, acc in (("A", fa, nieve_a), ("B", fb, nieve_b), ("C", fc, nieve_c)):
                                if fx is None:
                                    var_ok[var] = False                     # sin factor: UNKNOWN, ni ×1 ni 0
                                else:
                                    acc[day] = acc.get(day, 0) + pr * fx * slr(tw) / 10.0
                            if gl == "probable":
                                nieve_prob[day] = nieve_prob.get(day, 0) + pr * slr(tw) / 10.0
                        elif tw > 1.0:
                            lluvia[day] = lluvia.get(day, 0) + pr
                        if t is not None and t > 0:
                            degh[day] = degh.get(day, 0) + t
                    if pr is not None and pr >= fase.PR_MIN and t is not None:
                        nodos, cap, glm = columna_hora(m, i, pr)
                        fz = fase.fase_en_cota(nodos, z, pr, glm, cap) if nodos else {"fase": "UNKNOWN"}
                        if fz.get("fase") in ENGELANTE and fz.get("mecanismo") == "subenfriada_sin_hielo":
                            engel_sub[day] = engel_sub.get(day, 0) + pr      # hipótesis sin hielo, sin capa cálida
                        elif fz.get("fase") in ENGELANTE:
                            engel[day] = engel.get(day, 0) + pr
                        elif set(fz.get("candidatas") or ()) & set(ENGELANTE):
                            engel_pos[day] = engel_pos.get(day, 0) + pr
                ventanas = {}
                for n in sorted({noche(x) for x in tiempos if noche(x)}):
                    idx = [i for i, x in enumerate(tiempos) if noche(x) == n]
                    if len(idx) < 16:
                        continue
                    e = [tw_e[i] for i in idx]
                    f = [tw_f[i] for i in idx]
                    if any(v is None for v in e):
                        ventanas[n] = None
                        continue
                    ventanas[n] = (racha_max([v <= -2 for v in e]), racha_max([v <= -4 for v in e]),
                                   racha_max([v is not None and v <= -2 for v in f]), sum(v <= -2 for v in e))
                por_m.append({"ventanas": ventanas, "nieve": nieve, "lluvia": lluvia, "degh": degh, "cub": cub,
                              **{f"nieve_{v}": d for v, d in (("A", nieve_a), ("B", nieve_b), ("C", nieve_c)) if var_ok[v]},
                              "relieve_disponible": bool(sample and doc),
                              "nieve_prob": nieve_prob, "sin_hielo": sin_hielo, "engel": engel, "engel_pos": engel_pos, "engel_sub": engel_sub,
                              "pr_tot": pr_tot, "pr_nv": pr_nv})
            noches = sorted({n for pm in por_m for n in pm["ventanas"]})
            vent = {}
            for n in noches:
                vals = [pm["ventanas"].get(n) for pm in por_m]
                ok = [v for v in vals if v is not None]
                if not ok:
                    vent[n] = "UNKNOWN"
                    continue
                vent[n] = {"p_ventana_tw-2": round(sum(v[0] >= 4 for v in ok) / len(ok), 2),
                           "p_ventana_tw-4": round(sum(v[1] >= 4 for v in ok) / len(ok), 2),
                           "p_ventana_tw-2_gradiente_fijo": round(sum(v[2] >= 4 for v in ok) / len(ok), 2),
                           "horas_tw-2_mediana": pct([v[3] for v in ok], 0.5), "miembros": len(ok)}
            diario, total = resumen_cota(por_m, dias, nm)
            res["cotas"][str(z)] = {"ventanas_noche": vent, "diario": diario, **total}
        # Viento 700 hPa y racha 10 m por día; inversión 850→700 por noche
        vd = {}
        for day in dias:
            idx = [i for i, x in enumerate(tiempos) if x[:10] == day]
            # miembro con alguna hora sin dato: fuera ese día (un hueco no es calma); < mitad de miembros: UNKNOWN
            wmax = [max(W70[m][i] for i in idx) for m in range(nm) if all(dato(W70, m, i) is not None for i in idx)]
            gmax = [max(G10[m][i] for i in idx) for m in range(nm) if all(dato(G10, m, i) is not None for i in idx)]
            dirs = [D70[m][i] for m in range(nm) for i in idx if D70[m][i] is not None]
            sx = sum(math.sin(math.radians(x)) for x in dirs)
            cx = sum(math.cos(math.radians(x)) for x in dirs)
            okw, okg = len(wmax) >= max(1, nm / 2), len(gmax) >= max(1, nm / 2)
            vd[day] = {"viento700_max_kmh_p50_p90": [pct(wmax, .5), pct(wmax, .9)] if okw else "UNKNOWN",
                       "p_viento700_ge60kmh": round(sum(w >= 60 for w in wmax) / len(wmax), 2) if okw else "UNKNOWN",
                       "direccion700_media": round(math.degrees(math.atan2(sx, cx)) % 360) if dirs else None,
                       "racha10m_max_kmh_p50_p90_superficie_modelo": [pct(gmax, .5), pct(gmax, .9)] if okg else "UNKNOWN",
                       **({"miembros_viento": len(wmax)} if len(wmax) < nm else {})}
        inv = {}
        for n in sorted({noche(x) for x in tiempos if noche(x)}):
            idx = [i for i, x in enumerate(tiempos) if noche(x) == n]
            if len(idx) < 16:
                continue
            fr = []
            for m in range(nm):
                c = 0
                for i in idx:
                    if None in (T85[m][i], T70[m][i], Z85[m][i], Z70[m][i]):
                        continue
                    lapse = (T70[m][i] - T85[m][i]) / ((Z70[m][i] - Z85[m][i]) / 1000)
                    c += lapse > -2.0  # estable/inversión: enfría menos de 2 °C/km entre 850 y 700 hPa
                fr.append(c)
            inv[n] = {"p_estable_ge8h": round(sum(c >= 8 for c in fr) / nm, 2), "horas_mediana": pct(fr, .5)}
        # contraste de precipitación 10 d (rejilla, sin cota): ECMWF ENS, GEFS, ICON-EU-EPS
        def tot10(dd):
            pm = miembros(dd["hourly"], "precipitation")
            return [sum(x for x in mm if x is not None) for mm in pm]
        ce, cg, ci = tot10(d), tot10(g), tot10(ic)
        res["viento"] = vd
        res["viento_relieve"] = viento_diario(dias, tiempos, W70, D70, nm, cima, sample)
        res["cima_viento"] = cima.get("nombre") if cima else "UNKNOWN"
        res["cubeta_base"] = cubeta_noches(sample, doc, tiempos, T2, CC, W70, nm, T85, zs)
        tope = list(cache_rel.values())          # solo se calcula en horas-miembro con nieve en alguna cota
        bn = rel.barrera_nodo(sample, d.get("latitude"), d.get("longitude"))
        res["relieve_diagnostico"] = {
            "frac_horas_nieve_A_en_tope": round(sum(1 for a, _, _ in tope if a is not None and a >= rel.REALCE_TOPE_DIAG)
                                                 / len(tope), 2) if tope else "UNKNOWN",
            "umbral_tope": rel.REALCE_TOPE_DIAG, "nodo_ensemble": [d.get("latitude"), d.get("longitude")],
            "barrera_punto_nodo_m": bn.get("barrera_m"), "nodo_tras_barrera": bn.get("nodo_tras_barrera"),
            "variante_recomendada": recomendada(res["cotas"], bool(sample and sample.get("p_oro_residual_mmh"))),
            "A_B_no_fiables": bool(bn.get("nodo_tras_barrera")),
            "nota": ("nodo del ensemble tras una barrera de relieve: su precipitación es de otra vertiente y A/B pueden "
                     "contar dos veces el relieve; usar C (relieve residual)" if bn.get("nodo_tras_barrera") else
                     "fracción alta en el tope = posible doble conteo; C usa el relieve residual (sin calibrar)")}
        res["contraste_arome_d0_2"] = contraste_arome(dt, dtn.get(slug), res["cotas"], cest)
        relleno = {}
        for zk, c in res["cotas"].items():
            if c.get("nieve_10d_cm_p10_p50_p90") != "UNKNOWN":
                continue
            if not dt or "hourly" not in dt:
                relleno[zk] = {"estado": "UNKNOWN", "motivo": f"{RELLENO_MODELO} no disponible"}
                continue
            relleno[zk] = {"fuente": f"{RELLENO_MODELO} (determinista, días 0–2)",
                           **rel.relleno_determinista(dt["hourly"], float(zk), dt.get("elevation"))}
        if relleno:
            res["relleno_bajo_superficie"] = relleno
        res["estabilidad_noche"] = inv
        res["precip_10d_mm_p10_p50_p90"] = {"ecmwf_ens": [pct(ce, .1), pct(ce, .5), pct(ce, .9)],
                                            "gefs": [pct(cg, .1), pct(cg, .5), pct(cg, .9)],
                                            "icon_eu_eps_hasta_5d": [pct(ci, .1), pct(ci, .5), pct(ci, .9)]}
        out["estaciones"][slug] = res
    dest = sys.argv[1] if len(sys.argv) > 1 else "prevision.json"
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("ok", emitido, crudo[:16])


if __name__ == "__main__":
    main()
