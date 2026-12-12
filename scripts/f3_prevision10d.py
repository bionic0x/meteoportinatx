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

EST = {"masella": ("Masella", 42.3440, 1.9013), "la-molina": ("La Molina", 42.3269, 1.9420),
       "grandvalira": ("Grandvalira", 42.5454, 1.6766), "ordino-arcalis": ("Ordino Arcalís", 42.6283, 1.4879),
       "pal-arinsal": ("Pal Arinsal", 42.5493, 1.4650), "font-romeu": ("Font-Romeu", 42.5315, 2.0292),
       "les-angles": ("Les Angles", 42.5714, 2.0564), "formigueres": ("Formiguères", 42.6245, 2.0515),
       "porte-puymorens": ("Porté-Puymorens", 42.5493, 1.7943)}
COTAS = [1700, 2000, 2300, 2600]
URL = "https://ensemble-api.open-meteo.com/v1/ensemble?"


def dato(serie, m, i):
    """serie[m][i] o None: si la API no sirvió la variable (p. ej. un nivel de presión), es UNKNOWN, no un error."""
    try:
        return serie[m][i]
    except (IndexError, TypeError):
        return None


def get(q):
    for i in range(5):
        try:
            with urllib.request.urlopen(URL + urllib.parse.urlencode(q), timeout=180) as r:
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
        diario[day] = {"nieve_cm_p10_p50_p90": [pct(nv, .1), pct(nv, .5), pct(nv, .9)],
                       "nieve_cm_solo_glaciacion_probable_p10_p50_p90": [pct(npb, .1), pct(npb, .5), pct(npb, .9)],
                       "mm_sin_hielo_p50_p90": [pct(sh, .5), pct(sh, .9)],
                       "mm_engelante_p50_p90": [pct(eg, .5), pct(eg, .9)],
                       "p_engelante_segun_modelo": round(sum(x > 0 for x in eg) / nm, 2),
                       "p_engelante_posible": round(sum(x > 0 or y > 0 for x, y in zip(eg, ep)) / nm, 2),
                       "p_nieve_ge5cm": round(sum(x >= 5 for x in nv) / nm, 2),
                       "p_nieve_ge15cm": round(sum(x >= 15 for x in nv) / nm, 2),
                       "p_lluvia_ge2mm": round(sum(x >= 2 for x in ll) / nm, 2),
                       "grados_hora_sobre0_mediana": pct(dh, .5)}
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
    if cv < 1:
        total["cobertura_perfil"] = math.floor(cv * 100) / 100  # 0,998 se publica como 0,99, no como 1
    return diario, total


def main():
    lat = ",".join(str(v[1]) for v in EST.values())
    lon = ",".join(str(v[2]) for v in EST.values())
    emitido = datetime.now(timezone.utc).isoformat(timespec="minutes")
    hv = ("temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,wind_gusts_10m,"
          "temperature_850hPa,relative_humidity_850hPa,geopotential_height_850hPa,"
          "temperature_700hPa,relative_humidity_700hPa,geopotential_height_700hPa,wind_speed_700hPa,wind_direction_700hPa,"
          "temperature_600hPa,relative_humidity_600hPa,geopotential_height_600hPa,"
          "temperature_500hPa,relative_humidity_500hPa,geopotential_height_500hPa")
    q_ens = {"latitude": lat, "longitude": lon, "elevation": ",".join("nan" for _ in EST), "models": "ecmwf_ifs025",
             "hourly": hv, "forecast_days": 10, "timezone": "GMT"}
    try:
        ens = get(q_ens)
    except Exception:  # noqa: BLE001  los niveles 600/500 hPa son opcionales: sin ellos la glaciación queda UNKNOWN
        q_ens["hourly"] = hv.split(",temperature_600hPa")[0]
        ens = get(q_ens)
    gefs = get({"latitude": lat, "longitude": lon, "elevation": ",".join("nan" for _ in EST), "models": "gfs025",
                "hourly": "precipitation", "forecast_days": 10, "timezone": "GMT"})
    icon = get({"latitude": lat, "longitude": lon, "elevation": ",".join("nan" for _ in EST), "models": "icon_eu_eps",
                "hourly": "precipitation", "forecast_days": 10, "timezone": "GMT"})
    ens = ens if isinstance(ens, list) else [ens]
    gefs = gefs if isinstance(gefs, list) else [gefs]
    icon = icon if isinstance(icon, list) else [icon]
    out = {"emitido_utc": emitido, "clase": "EXPERIMENTAL (sombra) — no es aviso oficial",
           "fuente": "Open-Meteo: ECMWF IFS ENS 0,25° (51), GEFS 0,25° (31), ICON-EU-EPS (40)",
           "cotas_m": COTAS, "estaciones": {}}
    crudo = hashlib.sha256(json.dumps([ens, gefs, icon], sort_keys=True).encode()).hexdigest()
    out["sha256_respuestas"] = crudo
    for (slug, (nombre, la, lo)), d, g, ic in zip(EST.items(), ens, gefs, icon):
        h, tiempos = d["hourly"], d["hourly"]["time"]
        zs = d.get("elevation")
        T2, RH2, PR = miembros(h, "temperature_2m"), miembros(h, "relative_humidity_2m"), miembros(h, "precipitation")
        T85, R85, Z85 = miembros(h, "temperature_850hPa"), miembros(h, "relative_humidity_850hPa"), miembros(h, "geopotential_height_850hPa")
        T70, R70, Z70 = miembros(h, "temperature_700hPa"), miembros(h, "relative_humidity_700hPa"), miembros(h, "geopotential_height_700hPa")
        W70, D70, G10 = miembros(h, "wind_speed_700hPa"), miembros(h, "wind_direction_700hPa"), miembros(h, "wind_gusts_10m")
        T60, R60, Z60 = miembros(h, "temperature_600hPa"), miembros(h, "relative_humidity_600hPa"), miembros(h, "geopotential_height_600hPa")
        T50, R50, Z50 = miembros(h, "temperature_500hPa"), miembros(h, "relative_humidity_500hPa"), miembros(h, "geopotential_height_500hPa")
        cache_fase = {}      # (miembro, hora) → (columna, nube, glaciación): se calcula una vez y vale para todas las cotas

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
        res = {"nombre": nombre, "superficie_modelo_m": zs, "miembros_ecmwf": nm, "cotas": {}}
        dias = sorted({t[:10] for t in tiempos})
        for z in COTAS:
            p_hpa = pressure_hpa_at(z)
            por_m = []  # por miembro: dict noche->(racha-2, racha-4, racha-2 fijo), dia->nieve, lluvia, deg-h
            for m in range(nm):
                tw_e, tw_f, nieve, lluvia, degh, cub = [], [], {}, {}, {}, {}
                nieve_prob, sin_hielo, engel, engel_pos = {}, {}, {}, {}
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
                        gl = columna_hora(m, i, pr)[2]["estado"] if pr >= fase.PR_MIN else None
                        if tw <= 0.5 and gl == "improbable":
                            sin_hielo[day] = sin_hielo.get(day, 0) + pr        # nube sin hielo: no cuenta como nieve (mm)
                        elif tw <= 0.5:
                            nieve[day] = nieve.get(day, 0) + pr * slr(tw) / 10.0  # cm
                            if gl == "probable":
                                nieve_prob[day] = nieve_prob.get(day, 0) + pr * slr(tw) / 10.0
                        elif tw > 1.0:
                            lluvia[day] = lluvia.get(day, 0) + pr
                        if t is not None and t > 0:
                            degh[day] = degh.get(day, 0) + t
                    if pr is not None and pr >= fase.PR_MIN and t is not None:
                        nodos, cap, glm = columna_hora(m, i, pr)
                        fz = fase.fase_en_cota(nodos, z, pr, glm, cap) if nodos else {"fase": "UNKNOWN"}
                        if fz.get("fase") in ENGELANTE:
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
                              "nieve_prob": nieve_prob, "sin_hielo": sin_hielo, "engel": engel, "engel_pos": engel_pos})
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
            wmax = [max((W70[m][i] or 0) for i in idx) for m in range(nm)]
            dirs = [D70[m][i] for m in range(nm) for i in idx if D70[m][i] is not None]
            sx = sum(math.sin(math.radians(x)) for x in dirs)
            cx = sum(math.cos(math.radians(x)) for x in dirs)
            gmax = [max((G10[m][i] or 0) for i in idx) for m in range(nm)]
            vd[day] = {"viento700_max_kmh_p50_p90": [pct(wmax, .5), pct(wmax, .9)],
                       "p_viento700_ge60kmh": round(sum(w >= 60 for w in wmax) / nm, 2),
                       "direccion700_media": round(math.degrees(math.atan2(sx, cx)) % 360) if dirs else None,
                       "racha10m_max_kmh_p50_p90_superficie_modelo": [pct(gmax, .5), pct(gmax, .9)]}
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
