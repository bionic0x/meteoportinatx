"""Pirineo — fase de la precipitación y glaciación de la nube (EXPERIMENTAL, HIPÓTESIS sin calibrar).

Por qué: la «cota de nieve» deducida solo del bulbo húmedo (Tw0 − 300 m) supone que hay cristales de hielo en la nube.
Si el tope de la nube es más cálido que ~−10 °C no se forman copos y, con T < 0 °C bajo la nube, lo que cae es lluvia o
llovizna engelante (se observó en la práctica el 11/12/2026: cota «a ratos inexistente»). Con solo 5 niveles de presión
(925–500 hPa) el tope de la nube se conoce con un margen de ±600–750 m: el resultado es un INTERVALO y un estado
(probable / dudosa / improbable / UNKNOWN), nunca una certeza. «Posible según el modelo» no es una observación de fase.

Umbrales: F = física general; C = convención del proyecto; H = HIPÓTESIS sin calibrar. Ninguno está calibrado con
observaciones locales. No es un aviso oficial ni sustituye a AEMET, Meteocat, Météo-France ni SMA.
"""
from __future__ import annotations

import math

import knowledge_base as kb

# ---- parámetros ---------------------------------------------------------------------------------------------
HR_NUBE = kb.PRIORS["cloud_humid_node_rh_pct"]["value"]        # H  HR >= -> nodo húmedo (nube probable)
HR_SECO = 75.0        # H  HR <  -> nodo seco (sin nube); entre ambos: dudoso (puede haber nube)
T_GLAC_SI = kb.PRIORS["cloud_top_ice_probable_c"]["value"]    # H  tope más cálido plausible <= esto -> glaciación probable (cristales ~ -10..-15 °C, F)
T_GLAC_NO = kb.PRIORS["cloud_top_ice_unlikely_c"]["value"]   # H  tope más frío plausible  >  esto -> glaciación improbable
PR_MIN = 0.1          # C  mm/h (igual que pirineo_orografia.PR_MIN_MMH)
PR_PROFUNDA = 2.0     # H  mm/h: precipitación intensa sugiere nube más profunda que la resuelta por 5 niveles
PR_LLOVIZNA = 1.0     # H  mm/h; llovizna solo con nube somera
ESP_LLOVIZNA = 1500.0 # H  m, espesor máximo de la nube para llamar llovizna
A_NIEVE = 35.0        # C  °C·m de área Tw>0 que aún deja nieve (≈ Tw0-100 m con 6,5 K/km: d²/300 = 33)
A_FUS = 300.0         # C  °C·m de fusión completa (≈ Tw0-300 m: d²/300 = 300)
A_CONG0, K_CONG = 200.0, 0.5   # H  recongelación completa si A- >= A_CONG0 + K_CONG·A+
MARGEN_T = 0.5        # H  °C: |T|<=margen -> fase marginal
EPS_Z = 2.0           # m

def rh_desde_td(t, td):
    """HR (%) de Magnus a partir de T y punto de rocío (°C); None si falta algo."""
    if t is None or td is None:
        return None
    return max(0.0, min(100.0, 100 * math.exp(17.62 * td / (243.12 + td) - 17.62 * t / (243.12 + t))))


def columna(lev):
    """Nodos ordenados por altura a partir de los niveles de profile_diag: cada uno con z, T, RH y Tw (None permitido).

    Los niveles bajo el terreno ya vienen descartados por profile_diag; el nodo de superficie lleva «sfc»."""
    return sorted(({"z": x["z"], "T": x.get("T"), "RH": x.get("RH"), "Tw": x.get("Tw"), "sfc": bool(x.get("sfc")),
                    "p": x.get("p")}
                   for x in lev if x.get("z") is not None), key=lambda n: n["z"])


def lerp(nodes, z, key):
    """Interpolación lineal en z; None fuera del rango o con extremos sin dato (nunca extrapola)."""
    pts = [n for n in nodes if n.get(key) is not None]
    for a, b in zip(pts, pts[1:]):
        if a["z"] - 1e-9 <= z <= b["z"] + 1e-9:
            w = (z - a["z"]) / (b["z"] - a["z"]) if b["z"] > a["z"] else 0.0
            return a[key] + w * (b[key] - a[key])
    return None

def area(nodes, key, z0, z1, sign):
    """∫ max(sign·key,0) dz entre z0 y z1 (°C·m), por tramos lineales con cruces exactos; None si falta dato."""
    if z1 <= z0: return 0.0
    zs_ = sorted({z0, z1} | {n["z"] for n in nodes if z0 < n["z"] < z1})
    vals = [lerp(nodes, z, key) for z in zs_]
    if any(v is None for v in vals): return None
    tot = 0.0
    for (za, va), (zb, vb) in zip(zip(zs_, vals), zip(zs_[1:], vals[1:])):
        a, b = sign * va, sign * vb
        if a >= 0 and b >= 0: tot += (a + b) / 2 * (zb - za)
        elif a > 0 > b: zc = za + (zb - za) * a / (a - b); tot += a / 2 * (zc - za)
        elif a < 0 < b: zc = za + (zb - za) * (-a) / (b - a); tot += b / 2 * (zb - zc)
    return tot

# ---- A) nube y glaciación -----------------------------------------------------------------------------------
def clase_hr(rh):
    return None if rh is None else ("H" if rh >= HR_NUBE else "S" if rh < HR_SECO else "D")

def capas_nubosas(nodes):
    """Capa principal = tramo continuo de nodos 'H' más bajo. Devuelve base/tope con intervalo de incertidumbre."""
    cls = [clase_hr(n["RH"]) for n in nodes]
    if not nodes or all(c is None for c in cls): return None
    i0 = next((i for i, c in enumerate(cls) if c == "H"), None)
    if i0 is None:
        return {"estado": "UNKNOWN" if any(c is None for c in cls) else "SIN_NUBE_RESUELTA"}
    j = i0
    while j + 1 < len(nodes) and cls[j + 1] == "H": j += 1
    # base
    if i0 == 0: base_min, base_max, base_c = nodes[0]["z"], nodes[0]["z"], nodes[0]["z"]
    else:
        a, b = nodes[i0 - 1], nodes[i0]
        base_min, base_max = a["z"], b["z"]
        base_c = (a["z"] + (b["z"] - a["z"]) * (HR_NUBE - a["RH"]) / (b["RH"] - a["RH"])) if a["RH"] is not None else None
        if cls[i0 - 1] is None: base_c = None      # nodo inferior sin HR: base solo acotada
    # tope: z del último nodo húmedo (mínimo) y primer nodo SECO por encima (máximo); D o None por encima -> sin cota máxima
    nxt = nodes[j + 1:] 
    primero_seco = next((n for n, c in zip(nxt, cls[j + 1:]) if c == "S"), None)
    censurado = primero_seco is None or (j + 1 < len(nodes) and cls[j + 1] is None)
    tope_sin_dato = j + 1 < len(nodes) and cls[j + 1] is None      # HR ausente justo sobre la capa: el tope no se puede acotar
    tope_min = nodes[j]["z"]
    tope_max = None if censurado else primero_seco["z"]
    if j + 1 < len(nodes) and cls[j + 1] == "S":
        a, b = nodes[j], nodes[j + 1]; tope_c = a["z"] + (b["z"] - a["z"]) * (a["RH"] - HR_NUBE) / (a["RH"] - b["RH"])
    else: tope_c = tope_min if censurado else (tope_min + tope_max) / 2
    t_hi = nodes[j]["T"]                                                  # T en el tope más bajo posible
    t_lo = lerp(nodes, tope_max, "T") if tope_max is not None else None   # T en el tope más alto posible (None = ≤ T_hi, sin cota)
    sup = [n for n, c in zip(nodes[j + 1:], cls[j + 1:]) if c == "H"]
    return {"estado": "OK", "base_rango_m": [base_min, base_max], "base_m": base_c,
            "tope_min_m": tope_min, "tope_max_m": tope_max, "tope_m": tope_c, "tope_censurado": censurado,
            "tope_sin_dato": tope_sin_dato,
            "niveles_altos": any(n.get("p") is not None and n["p"] <= 600 and not n["sfc"] for n in nodes),
            "t_tope_c": {"calida": t_hi, "fria": t_lo, "central": lerp(nodes, tope_c, "T")},
            "capa_superior": ({"tope_min_m": sup[-1]["z"], "t_c": sup[-1]["T"]} if sup else None),
            "espesor_min_m": tope_min - base_max,
            "espesor_max_m": None if tope_max is None else tope_max - base_min}

def glaciacion(capas, pr=None):
    """Estado: probable / dudosa / improbable / UNKNOWN. Nunca 'segura': 5 niveles no lo permiten."""
    if capas is None: return {"estado": "UNKNOWN", "motivo": "sin HR/T en superficie"}
    if capas["estado"] == "UNKNOWN": return {"estado": "UNKNOWN", "motivo": "sin HR en ningún nivel húmedo y con niveles ausentes"}
    if capas["estado"] == "SIN_NUBE_RESUELTA":
        return {"estado": "UNKNOWN", "motivo": "ningún nivel con HR>=%d: nube más fina que la resolución vertical o ausente" % HR_NUBE}
    if capas.get("tope_sin_dato"):
        return {"estado": "UNKNOWN", "motivo": "HR ausente sobre el último nivel húmedo: el tope de la nube no se puede acotar"}
    if capas["tope_censurado"] and not capas.get("niveles_altos"):
        return {"estado": "UNKNOWN", "motivo": "faltan los niveles altos (≤600 hPa): el tope de la nube no se puede acotar"}
    th, tl = capas["t_tope_c"]["calida"], capas["t_tope_c"]["fria"]
    if th is None: return {"estado": "UNKNOWN", "motivo": "T del último nivel húmedo ausente"}
    if th <= T_GLAC_SI: est, mot = "probable", f"incluso el tope más bajo posible ({th:.1f} °C) <= {T_GLAC_SI:g} °C"
    elif tl is not None and tl > T_GLAC_NO: est, mot = "improbable", f"incluso el tope más alto posible ({tl:.1f} °C) > {T_GLAC_NO:g} °C"
    else: est, mot = "dudosa", f"T del tope entre {('<=' + format(th, '.1f')) if tl is None else format(tl, '.1f') + '…' + format(th, '.1f')} °C: intervalo cruza la banda {T_GLAC_SI:g}…{T_GLAC_NO:g}"
    if est == "improbable" and pr is not None and pr >= PR_PROFUNDA:
        est, mot = "dudosa", mot + f"; pero precipitación >= {PR_PROFUNDA} mm/h sugiere nube más profunda"
    elif est == "improbable" and (pr is None or pr < PR_MIN):
        est, mot = "dudosa", mot + "; sin precipitación evaluable en el modelo: no se descarta el hielo (UNKNOWN no es cero)"
    if est != "probable" and capas.get("capa_superior") and capas["capa_superior"]["t_c"] is not None \
            and capas["capa_superior"]["t_c"] <= T_GLAC_SI:
        est, mot = "dudosa", mot + "; capa superior fría separada por capa seca (siembra posible, sublimación incierta)"
    sesgo = None
    if est == "dudosa":
        c = capas["t_tope_c"]["central"]
        sesgo = None if c is None else ("hielo" if c <= -12.5 else "agua" if c > -12.5 else None)
    return {"estado": est, "motivo": mot, "sesgo": sesgo}

# ---- B) fase por cota ---------------------------------------------------------------------------------------
def tw0_info(nodes):
    """Cero de bulbo húmedo con estado explícito (compat con _zero_height)."""
    pts = [n for n in nodes if n["Tw"] is not None]
    if not pts: return {"estado": "UNKNOWN", "tw0_m": None}
    if pts[0]["Tw"] <= 0: return {"estado": "CENSURADA_SUPERFICIE", "tw0_m": pts[0]["z"]}   # «≤ zs»
    for a, b in zip(pts, pts[1:]):
        if a["Tw"] > 0 >= b["Tw"]: return {"estado": "OK", "tw0_m": a["z"] + (b["z"] - a["z"]) * a["Tw"] / (a["Tw"] - b["Tw"])}
    return {"estado": "TW_POSITIVA_TODA_LA_COLUMNA", "tw0_m": None}

def cotas_compat(nodes, glac, capa_calida):
    """Mantiene cota_copo_m/cuajado/acum; añade cota_estado. Devuelve (cotas, cota_estado, cota_condicion)."""
    z0 = tw0_info(nodes); out = {"cota_copo_m": None, "cota_cuajado_m": None, "cota_acum_m": None}
    g = (glac or {}).get("estado", "UNKNOWN")
    cond = "GLACIACION_DUDOSA" if g == "dudosa" else "GLACIACION_SIN_VERIFICAR" if g == "UNKNOWN" else None
    if capa_calida: return out, "CAPA_CALIDA", cond
    if g == "improbable": return out, "SIN_HIELO", None
    if z0["estado"] in ("UNKNOWN", "TW_POSITIVA_TODA_LA_COLUMNA"): return out, z0["estado"], cond
    w = z0["tw0_m"]
    zsup = nodes[0]["z"] if nodes[0].get("sfc") else None       # sin superficie del modelo (perfil antiguo) no se recorta
    clip = lambda v: round(max(v, zsup) if zsup is not None else v, 0)   # nunca por debajo de la superficie del modelo
    out = {"cota_copo_m": clip(w - 300), "cota_cuajado_m": clip(w - 100), "cota_acum_m": clip(w + 200)}
    est = "CENSURADA_SUPERFICIE" if z0["estado"] == "CENSURADA_SUPERFICIE" or (zsup is not None and w - 300 < zsup) else "OK"
    return out, est, cond

def _escenario(nodes, z, pr, hielo, cap, fusion_m=0.0):
    ztop = nodes[-1]["z"] if (not cap or cap.get("estado") != "OK") else min(nodes[-1]["z"], cap["tope_m"])
    ztop = max(ztop, z)
    Tz, Twz = lerp(nodes, z, "T"), lerp(nodes, z, "Tw")
    if Tz is None or Twz is None: return {"fase": "UNKNOWN", "motivo": "T/Tw sin dato en la cota"}
    # ¿hay capa cálida elevada (Tw>0 con aire Tw<=0 entre medias)? entonces la fusión intensa no se aplica
    zz = sorted({z, ztop} | {n["z"] for n in nodes if z < n["z"] < ztop}); tws = [lerp(nodes, x, "Tw") for x in zz]
    elevada = any(a is not None and b is not None and a <= 0 < b for a, b in zip(tws, tws[1:]))
    zeval = z if elevada else min(z + (fusion_m or 0.0), ztop)
    Ap = area(nodes, "Tw", zeval, ztop, +1)
    if Ap is None: return {"fase": "UNKNOWN", "motivo": "perfil con huecos sobre la cota"}
    # base de la capa cálida más próxima por encima y cuña fría bajo ella
    zb = z if Twz > 0 else next((x for x, v in zip(zz, tws) if v is not None and v > 0), None)
    Am = area(nodes, "T", z, zb, -1) if (zb is not None and zb > z) else 0.0
    marginal = abs(Tz) <= MARGEN_T
    req = A_CONG0 + K_CONG * Ap
    info = {"A_mas": round(Ap), "A_menos": None if Am is None else round(Am), "T_c": round(Tz, 1), "Tw_c": round(Twz, 1), "elevada": elevada}
    if hielo:
        if Ap < A_NIEVE: f = "nieve"
        elif zb is not None and zb > z and Tz <= 0 and Am is not None and Am >= req: f = "hielo_granulado_posible"
        elif Ap < A_FUS: f = "mixta"
        elif Tz > 0: f = "lluvia"
        else: f = "lluvia_engelante"
        if f == "lluvia_engelante" and Am is not None and Am >= 0.5 * req: info["alternativa"] = "hielo_granulado_posible"
    else:
        if Tz > 0: f = "lluvia"
        elif zb is not None and zb > z and Am is not None and Am >= req and Ap >= A_NIEVE: f = "hielo_granulado_posible"
        else: f = "lluvia_engelante"
        # Sin capa cálida por encima el agua líquida a T<=0 no viene de una fusión: es agua subenfriada que depende de
        # la hipótesis «sin hielo en la nube» (prior sin calibrar). Se etiqueta aparte para no contarla como engelante clásico.
        if f == "lluvia_engelante" and not (zb is not None and zb > z): info["mecanismo"] = "subenfriada_sin_hielo"
        ok = cap and cap.get("estado") == "OK"
        if f in ("lluvia", "lluvia_engelante") and pr < PR_LLOVIZNA and ok:
            if cap["espesor_max_m"] is not None and cap["espesor_max_m"] <= ESP_LLOVIZNA:
                f = "llovizna_engelante" if f == "lluvia_engelante" else "lluvia"; info["subtipo"] = "llovizna"
            elif cap["espesor_min_m"] <= ESP_LLOVIZNA: info["subtipo"] = "llovizna_posible"
    if hielo is not None and elevada and Tz <= 0 and f in ("mixta", "lluvia_engelante", "llovizna_engelante"): info["riesgo_hielo_suelo"] = True
    if marginal and f in ("nieve", "lluvia", "lluvia_engelante", "llovizna_engelante", "mixta"): info["marginal"] = True
    return {"fase": f, **info}

def fase_en_cota(nodes, z, pr, glac, cap, fusion_m=0.0):
    """Fase en la cota z con precipitación pr (mm/h). Devuelve fase + trazas. Nunca None."""
    if pr is None: return {"fase": "UNKNOWN", "motivo": "precipitación ausente"}
    if pr < PR_MIN: return {"fase": "sin_precipitacion"}
    if not nodes: return {"fase": "UNKNOWN", "motivo": "sin columna"}
    if z < nodes[0]["z"] - EPS_Z: return {"fase": "UNKNOWN", "motivo": "cota bajo la superficie del modelo"}
    if z > nodes[-1]["z"]: return {"fase": "UNKNOWN", "motivo": "cota sobre el último nivel"}
    z = max(z, nodes[0]["z"])                      # entre zs-2 y zs+2: se toma el nodo de superficie
    extra = {}
    if cap and cap.get("estado") == "OK" and cap["tope_max_m"] is not None and z >= cap["tope_max_m"]:
        return {"fase": "sin_precipitacion", "motivo": "cota por encima del tope de nube estimado (SUPUESTO)", "sobre_tope": True}
    if cap and cap.get("estado") == "OK" and z > cap["tope_min_m"]: extra["borde_de_nube"] = True
    g = (glac or {}).get("estado", "UNKNOWN")
    escs = {"probable": [True], "improbable": [False], "dudosa": [True, False], "UNKNOWN": [True, False]}[g]
    res = [_escenario(nodes, z, pr, h, cap, fusion_m) for h in escs]
    if g == "UNKNOWN": extra["glaciacion_sin_verificar"] = True
    if len(res) == 1: return {**res[0], **extra, "glaciacion": g}
    a, b = res
    out = {"fase_si_hielo": a["fase"], "fase_sin_hielo": b["fase"], "glaciacion": g, **extra}
    if a["fase"] == b["fase"]: return {"fase": a["fase"], **{k: v for k, v in a.items() if k != "fase"}, **out}
    return {"fase": "UNKNOWN", "motivo": "glaciación dudosa y las dos hipótesis dan fases distintas",
            "candidatas": sorted({a["fase"], b["fase"]}), **out}

# ---- C) interacciones ---------------------------------------------------------------------------------------
EVAP_MOD, EVAP_ALTO = 0.05, 0.30      # H  km·(1-HR): índice de evaporación bajo nube
def evap_subnube(nodes, z, cap, pr):
    """Precipitación que cae a z desde una base de nube por encima de z: ¿virga/enfriamiento evaporativo?"""
    Tz, Tw = lerp(nodes, z, "T"), lerp(nodes, z, "Tw")
    if cap is None or cap.get("estado") != "OK" or Tz is None or Tw is None or pr is None:
        return {"estado": "UNKNOWN", "indice": None, "dep_psicrometrica_c": None}
    prof = (cap["base_m"] or cap["base_rango_m"][1]) - z
    dep = round(Tz - Tw, 1)
    if prof <= 100: return {"estado": "OK", "indice": 0.0, "dep_psicrometrica_c": dep, "lectura": "estación dentro de la nube"}
    rhs = [lerp(nodes, x, "RH") for x in (z, z + prof / 2, z + prof)]
    if any(r is None for r in rhs): return {"estado": "UNKNOWN", "indice": None, "dep_psicrometrica_c": dep}
    idx = prof / 1000 * (1 - sum(rhs) / len(rhs) / 100)
    lect = "despreciable" if idx < EVAP_MOD else "moderada" if idx < EVAP_ALTO else "alta: virga probable"
    return {"estado": "OK", "indice": round(idx, 2), "dep_psicrometrica_c": dep, "lectura": lect}

FR_BLOQ, FR_SOBRE = 0.5, 1.0         # H (F: Fr~1 separa bloqueo de paso sobre la cima; h=1000 m es convención)
def regimen_froude(fr):
    return {"regimen": "UNKNOWN"} if fr is None else {"regimen": "bloqueado" if fr < FR_BLOQ else "transicion" if fr < FR_SOBRE else "sobre_cima", "froude": fr}

ADV_VEER_DEG, ADV_V_MIN_KMH = 30.0, 20.0   # H
def adveccion_termica(dir_alta, v_alta, dir_baja, v_baja, dT850_6h=None):
    """Cizalladura direccional 700→500 (viento térmico): giro horario con la altura = advección cálida; antihorario = fría.
    Solo patrón; no localiza frentes."""
    if None in (dir_alta, dir_baja, v_alta, v_baja): return {"estado": "UNKNOWN"}
    if min(v_alta, v_baja) < ADV_V_MIN_KMH: return {"estado": "no_concluyente", "motivo": "viento débil"}
    d = (dir_alta - dir_baja + 180) % 360 - 180
    sg = "calida" if d >= ADV_VEER_DEG else "fria" if d <= -ADV_VEER_DEG else "neutra"
    if dT850_6h is not None and sg in ("calida", "fria") and (dT850_6h > 0) != (sg == "calida"):
        return {"estado": "no_concluyente", "motivo": "cizalladura y tendencia de T850 discrepan", "veering_deg": round(d)}
    return {"estado": sg, "veering_deg": round(d), "dT850_6h": dT850_6h}

# ---- B2) etiqueta diaria de régimen -------------------------------------------------------------------------------
REG_MIN_FRAC = 0.5      # H: fracción mínima de horas con dato para etiquetar el día; por debajo, UNKNOWN
REG_DOM_FRAC = 0.5      # H: un estado es «dominante» si supera esta fracción de las horas con dato; si no, «mixto»
SECTORES_8 = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]

def _dominante(valores):
    """Estado dominante entre horas con dato. Devuelve (estado, conteo); «mixto» si ninguno supera REG_DOM_FRAC."""
    cuenta = {}
    for v in valores:
        if v is not None: cuenta[v] = cuenta.get(v, 0) + 1
    n = sum(cuenta.values())
    if not n: return "UNKNOWN", {}
    top, c = max(cuenta.items(), key=lambda kv: kv[1])
    return (top if c / n > REG_DOM_FRAC else "mixto"), cuenta

def regimen_dia(horas):
    """Etiqueta de régimen de un día a partir de horas de perfil (dicts con dir700, viento700_kmh, regimen_froude,
    adveccion, pr_mm). DESCRIPTIVA y EXPERIMENTAL: resume el flujo y el régimen del modelo, no predice nada.

    - Sector: media circular de dir700 ponderada por la velocidad; si hay horas con precipitación (pr_mm ≥ PR_MIN) se usan
      solo esas («con_precipitacion»), porque es el flujo que acompaña a la precipitación el que importa para el relieve.
    - Constancia R (0–1): longitud de la resultante; R baja = dirección cambiante, el sector es poco informativo.
    - Froude y advección: estado dominante, o «mixto»; UNKNOWN no se cuenta como ningún estado y no es calma.
    Sin ≥ REG_MIN_FRAC de horas con dirección, todo es UNKNOWN."""
    n = len(horas or [])
    if not n: return {"estado": "UNKNOWN", "motivo": "sin horas"}
    con_dir = [h for h in horas if h.get("dir700") is not None and h.get("viento700_kmh") is not None]
    if len(con_dir) / n < REG_MIN_FRAC:
        return {"estado": "UNKNOWN", "motivo": "menos de la mitad de las horas tiene viento a 700 hPa", "horas": n, "horas_con_dato": len(con_dir)}
    lluvia = [h for h in con_dir if h.get("pr_mm") is not None and h["pr_mm"] >= PR_MIN]
    uso, base = ("con_precipitacion", lluvia) if lluvia else ("todas", con_dir)
    sx = sum(h["viento700_kmh"] * math.sin(math.radians(h["dir700"])) for h in base)
    cy = sum(h["viento700_kmh"] * math.cos(math.radians(h["dir700"])) for h in base)
    tot = sum(h["viento700_kmh"] for h in base)
    if tot <= 0:
        sector, R = None, 0.0
    else:
        d = (math.degrees(math.atan2(sx, cy)) + 360) % 360
        sector, R = SECTORES_8[int(((d + 22.5) % 360) // 45)], round(math.hypot(sx, cy) / tot, 2)
    fr, fr_c = _dominante([(h.get("regimen_froude") or {}).get("regimen") for h in base if (h.get("regimen_froude") or {}).get("regimen") != "UNKNOWN"])
    # capa de presión con la que se calculó N en cada hora (850–700, o 700–600 / 700–500 en puntos altos); los Froude de
    # capas distintas no son estrictamente comparables, así que la mezcla se declara
    capas = {"-".join(str(x) for x in h["froude_capa_hpa"]): 0 for h in base if h.get("froude_capa_hpa")}
    for h in base:
        if h.get("froude_capa_hpa"): capas["-".join(str(x) for x in h["froude_capa_hpa"])] += 1
    fr_capa = None if not capas else (next(iter(capas)) if len(capas) == 1 else "mixta")
    ad, ad_c = _dominante([(h.get("adveccion") or {}).get("estado") for h in base
                           if (h.get("adveccion") or {}).get("estado") in ("calida", "fria", "neutra")])
    return {"estado": "OK", "sector": sector, "constancia": R, "sector_calculado_con": uso, "horas_base": len(base),
            "horas": n, "horas_con_dato": len(con_dir), "froude": fr, "froude_horas": fr_c, "froude_capa_hpa": fr_capa, "froude_capa_horas": capas, "adveccion": ad, "adveccion_horas": ad_c,
            "etiqueta": " · ".join(x for x in (sector, fr if fr != "UNKNOWN" else None, ("adv. " + ad) if ad not in ("UNKNOWN",) else None, (("Fr capa mixta" if fr_capa == "mixta" else "Fr capa " + fr_capa + " hPa") if fr_capa not in (None, "850-700") else None)) if x),
            "nota": "descriptivo: el relieve fino no se modula con este régimen todavía (HIPÓTESIS sin calibrar)"}

def regimen_diario(perfil):
    """{día UTC: regimen_dia(horas de ese día)} para una lista de horas de perfil con campo «t»."""
    dias = {}
    for h in perfil or []:
        t = h.get("t")
        if isinstance(t, str) and len(t) >= 10: dias.setdefault(t[:10], []).append(h)
    return {d: regimen_dia(hs) for d, hs in sorted(dias.items())}

def foehn_efecto(hit, tw_barlo, tw_sota, t_sota, v700_kmh):
    """Efectos derivados de un hit de foehn_diag; todo con datos del propio modelo.

    tw_barlo debe venir ya reducido a la altitud del sotavento (convención del proyecto); sin él no hay dTw."""
    if None in (tw_sota, t_sota): return {"estado": "UNKNOWN"}
    out = {"estado": "OK", "dTw_c": None if tw_barlo is None else round(tw_sota - tw_barlo, 1),
           "T_menos_Tw_sota_c": round(t_sota - tw_sota, 1)}
    out["seco_calido"] = out["T_menos_Tw_sota_c"] >= 3.0                 # H
    out["favorable_nieve_producida"] = bool(tw_sota <= -2.0)              # C (umbral de f3); el viento reduce la eficiencia
    out["viento_limita_produccion"] = bool(v700_kmh is not None and v700_kmh >= 36)
    return out

# ---- C2) föhn sobre fondo frío ----------------------------------------------------------------------------------
V700_LIBRE, V700_MEZCLA = 6.0, 14.0      # m/s, convención de pirineo_orografia (CALMA_LIBRE_MS / CALMA_MEZCLA_MS)
def foehn_fondo_frio(hit_foehn, v700_ms, cpi_calibrable, tmin_est_c, t_arriba_c, noche_clara_factor):
    """Aire frío residual en la cubeta bajo flujo cálido y seco encima: capa cálida posible que el modelo borra.
    Solo activa con: hit de foehn_diag, viento 700 en la banda de erosión parcial, cubeta calibrada y estimación OK."""
    if not hit_foehn: return {"estado": "NO_APLICA"}
    if None in (v700_ms, tmin_est_c, t_arriba_c, noche_clara_factor) or not cpi_calibrable: return {"estado": "UNKNOWN"}
    if v700_ms >= V700_MEZCLA: return {"estado": "NO_APLICA", "motivo": "mezcla total: la cubeta se destruye"}
    if v700_ms <= V700_LIBRE: return {"estado": "NO_APLICA", "motivo": "calma: no hay föhn efectivo en el fondo"}
    activo = tmin_est_c <= 0 < t_arriba_c and noche_clara_factor > 0
    return {"estado": "OK", "capa_calida_posible": activo, "t_fondo_est_c": tmin_est_c}
