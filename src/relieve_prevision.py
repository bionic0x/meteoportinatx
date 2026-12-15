#!/usr/bin/env python3
"""Adaptación de las previsiones por ensemble al relieve del Pirineo oriental (EXPERIMENTAL, en sombra).

Funciones puras, solo biblioteca estándar, sobre las tablas de `pirineo_orografia.json`:

- `factores`: factor de precipitación por relieve de un punto con el viento a 700 hPa de un miembro y una hora.
  · bruto = 1 (el modelo tal cual);
  · A = `pirineo_orografia.forzamiento().realce` (Smith–Barstad; solo realza, nunca resta);
  · B = A, salvo en «sombra» (forzamiento < 0,1 mm/h con U700 ≥ 8 m/s): ahí baja de forma continua de A
    (en 0,1 mm/h) a 0,7 (en 0 mm/h), sin salto en el umbral.
  · C = realce con el forzamiento sobre el relieve RESIDUAL (DEM − orografía del modelo, `p_oro_residual_mmh`), que no
    vuelve a contar el relieve que el ensemble ya lleva; la sombra la decide el forzamiento completo, como en B.
    Es la variante recomendada.
  · `en_tope`: A ≥ 1,8 (cerca del tope de 2). Diagnóstico de posible doble conteo: el ensemble de 0,25° ya
    resuelve parte de la orografía y Smith–Barstad se calcula sobre el relieve completo, no sobre el residual.
- `k_abrigo` y `viento_efectivo`: viento a 700 hPa reducido por el abrigo del relieve a barlovento del punto.
- `calibrar_k_abrigo`: ajusta k por clase de abrigo con cierres de remontes por viento observados.
- `columna_valida`: elige, entre celdas vecinas del modelo, la que tiene la superficie por debajo de la cota.
- `relleno_determinista`: nieve y Tw de un modelo de alta resolución (AROME) cuando la cota queda por debajo de
  la superficie del ensemble; solo si la superficie de ese modelo está a ≤ 150 m de la cota.
- `cubeta_punto`: mínima de cubeta fría con `tmin_cubeta`, en puntos calibrables (OK) o candidatos (EN_CONTRASTE),
  descontando la inversión que el perfil del modelo ya resuelve entre la superficie y 850 hPa.
- `hielo_por_niebla`: horas con T ≤ 0 °C y humedad ≥ 95 % (escarcha, cencellada o placas por niebla engelante).
- `escarcha_o_niebla`: con T y Td: T ≤ 0 °C y saturación sobre hielo (HR_hielo ≥ 100 %) o HR sobre agua ≥ 95 %.

Todos los coeficientes son HIPÓTESIS sin calibrar. Sin dato es UNKNOWN (None), nunca 0. No es un aviso oficial.
"""
from __future__ import annotations

import math

import pirineo_orografia as oro
from weather_core import pressure_hpa_at, wet_bulb_psychro

VERSION = "0.1.0"
SOMBRA_FACTOR = 0.7           # HIPÓTESIS: reducción a sotavento cuando Smith–Barstad no da forzamiento
SOMBRA_U_MIN_MS = 8.0         # flujo mínimo para hablar de sombra (con calma no hay sotavento que valga)
SOMBRA_P_MAX_MMH = 0.1        # mismo umbral que la etiqueta «sin realce (posible sombra)» del módulo de relieve
K_ABRIGO = {"abrigado": 0.6, "intermedio": 0.8, "expuesto": 1.0}   # HIPÓTESIS hasta calibrar con cierres
RELLENO_DZ_MAX_M = 150.0      # superficie del modelo determinista a ≤ 150 m de la cota
GRADIENTE_K_M = 0.0065        # solo para salvar ≤ 150 m de diferencia de cota en el relleno
NIEBLA_HR_MIN = 95.0          # HIPÓTESIS: humedad para escarcha o niebla engelante sobre la calzada
REALCE_TOPE_DIAG = 1.8        # A ≥ 1,8: diagnóstico «cerca del tope» (posible doble conteo con el modelo)
BARRERA_NODO_M = 300.0        # HIPÓTESIS: nodo del ensemble tras ≥ 300 m de relieve → A y B no fiables (otra vertiente)
CALIBRACION_N_MIN = 30        # registros mínimos por clase para publicar un k ajustado


def factores(sample: dict, doc: dict, wdir: float | None, wkmh: float | None) -> dict:
    """Factores de relieve de un punto para una hora. Sin viento o sin tabla: UNKNOWN (A y B = None)."""
    u = None if wkmh is None else max(0.0, wkmh) / 3.6
    f = oro.forzamiento(sample, doc, wdir, u)
    if f["estado"] != "OK":
        return {"estado": "UNKNOWN", "bruto": 1.0, "A": None, "B": None, "C": None, "p_oro_mmh": None}
    a = f["realce"]
    p = f["p_oro_mmh"]
    sombra = p < SOMBRA_P_MAX_MMH and u >= SOMBRA_U_MIN_MS
    b = _con_sombra(a, p, sombra)
    c = None
    if isinstance(sample.get("p_oro_residual_mmh"), list) and len(sample["p_oro_residual_mmh"]) == 16:
        pr = oro.interp_dir(sample["p_oro_residual_mmh"], wdir) * max(0.0, u) / doc["modelo"]["U_ref_ms"]
        ar = min(oro.REALCE_MAX, 1.0 + oro.PESO_ORO * pr / oro.REALCE_REF_MMH)
        # La sombra la decide el forzamiento COMPLETO: un residual pequeño casi siempre significa «relieve que el
        # modelo ya resuelve», no sotavento. El residual solo da el realce.
        c = round(_con_sombra(ar, p, sombra), 3)
    return {"estado": "OK", "bruto": 1.0, "A": a, "B": round(b, 3), "C": c, "p_oro_mmh": p, "sombra": sombra,
            "en_tope": a >= REALCE_TOPE_DIAG}


def _con_sombra(a: float, p: float, sombra: bool) -> float:
    """En sombra, de a (con p = umbral) a SOMBRA_FACTOR (con p = 0), de forma continua."""
    return SOMBRA_FACTOR + (a - SOMBRA_FACTOR) * (p / SOMBRA_P_MAX_MMH) if sombra else a


def barrera_nodo(sample: dict | None, lat: float | None, lon: float | None) -> dict:
    """Relieve entre el punto y el nodo que usó el ensemble (`barrera_nodos`). UNKNOWN sin tabla o sin nodo."""
    if not sample or lat is None or lon is None:
        return {"estado": "UNKNOWN", "barrera_m": None, "nodo_tras_barrera": None}
    k = f"{round(lat * 4) / 4},{round(lon * 4) / 4}"
    b = (sample.get("barrera_nodos") or {}).get(k)
    if b is None:
        return {"estado": "UNKNOWN", "nodo": k, "barrera_m": None, "nodo_tras_barrera": None}
    return {"estado": "OK", "nodo": k, "barrera_m": b, "nodo_tras_barrera": b >= BARRERA_NODO_M}


def k_abrigo(sample: dict | None, wdir: float | None, tabla: dict | None = None) -> float | None:
    """Coeficiente de reducción del viento por abrigo; None si no hay tabla o dirección (UNKNOWN)."""
    if not sample:
        return None
    ab = oro.abrigo_sector(sample, wdir)
    if ab.get("estado") != "OK":
        return None
    return (tabla or K_ABRIGO)[ab["abrigo_clase"]]


def viento_efectivo(sample: dict | None, wdir: float | None, wkmh: float | None, tabla: dict | None = None) -> float | None:
    k = k_abrigo(sample, wdir, tabla)
    return None if k is None or wkmh is None else wkmh * k


def calibrar_k_abrigo(registros: list[dict], umbral_kmh: float = 60.0) -> dict:
    """Ajusta k por clase con registros {abrigo_clase, v700_kmh, cerrado_por_viento: bool}.

    Para cada clase busca, en una rejilla de 0,30 a 1,20, el k que maximiza el acierto de la regla
    «cierre si v700·k ≥ umbral». Con menos de CALIBRACION_N_MIN registros en la clase: INSUFICIENTE.
    Devuelve también el acierto del k por defecto, para ver si el ajuste mejora algo.
    """
    out = {}
    for clase in K_ABRIGO:
        rs = [r for r in registros if r.get("abrigo_clase") == clase and r.get("v700_kmh") is not None
              and isinstance(r.get("cerrado_por_viento"), bool)]
        if len(rs) < CALIBRACION_N_MIN:
            out[clase] = {"estado": "INSUFICIENTE", "n": len(rs), "k": K_ABRIGO[clase]}
            continue

        def acierto(k):
            return sum((r["v700_kmh"] * k >= umbral_kmh) == r["cerrado_por_viento"] for r in rs) / len(rs)
        rejilla = [round(0.30 + 0.05 * i, 2) for i in range(19)]
        mejor = max(rejilla, key=lambda k: (acierto(k), -abs(k - K_ABRIGO[clase])))
        out[clase] = {"estado": "AJUSTADO", "n": len(rs), "k": mejor, "acierto": round(acierto(mejor), 3),
                      "acierto_k_defecto": round(acierto(K_ABRIGO[clase]), 3)}
    return out


def columna_valida(celdas: list[dict], z: float) -> dict | None:
    """Entre celdas vecinas {zs, ...}, la de superficie más alta que siga por debajo de z (perfil que contiene z).

    None si ninguna tiene la superficie por debajo: la cota queda UNKNOWN, no se extrapola.
    """
    ok = [c for c in celdas if c.get("zs") is not None and c["zs"] <= z + 2]
    return max(ok, key=lambda c: c["zs"]) if ok else None


def celdas_vecinas(lat: float, lon: float, paso: float = 0.25) -> list[tuple[float, float]]:
    """Los cuatro nodos de la malla regular (p. ej. 0,25°) que rodean el punto."""
    la0, lo0 = math.floor(lat / paso) * paso, math.floor(lon / paso) * paso
    return [(round(la0 + i * paso, 4), round(lo0 + j * paso, 4)) for i in (0, 1) for j in (0, 1)]


def _td(t, hr):
    if t is None or hr is None or hr <= 0:
        return None
    g = math.log(min(hr, 100) / 100) + 17.62 * t / (243.12 + t)
    return 243.12 * g / (17.62 - g)


def relleno_determinista(serie: dict, z: float, zs: float | None) -> dict:
    """Nieve diaria (cm) y Tw mínima en la cota z con un modelo determinista de alta resolución.

    serie: {"time": [...], "temperature_2m": [...], "relative_humidity_2m": [...], "precipitation": [...]}.
    Solo si |z − zs| ≤ RELLENO_DZ_MAX_M (la diferencia se salva con −6,5 °C/km); si no, NO_APLICA.
    """
    if zs is None or abs(z - zs) > RELLENO_DZ_MAX_M:
        return {"estado": "NO_APLICA", "motivo": "superficie del modelo determinista lejos de la cota", "zs": zs}
    T, H, P = (serie.get(k) or [] for k in ("temperature_2m", "relative_humidity_2m", "precipitation"))
    p = pressure_hpa_at(z)
    dias: dict[str, dict] = {}
    for i, t in enumerate(serie.get("time") or []):
        if i >= len(T) or i >= len(H) or T[i] is None or H[i] is None:
            continue
        tz = T[i] - GRADIENTE_K_M * (z - zs)
        td = _td(tz, H[i])
        tw = wet_bulb_psychro(tz, td, p) if td is not None else None
        d = dias.setdefault(t[:10], {"nieve_cm": 0.0, "tw_min": None, "horas": 0})
        d["horas"] += 1
        pr = P[i] if i < len(P) and P[i] is not None else None
        if pr is None:
            d["sin_precip"] = d.get("sin_precip", 0) + 1     # hora sin precipitación conocida: el día no suma 0
        if tw is None:
            # HR ≤ 0 (dato imposible o ausente): sin Tw la fase es UNKNOWN. Solo una hora seca conocida (pr = 0) no
            # puede sumar nieve; si llovía, la nieve del día es UNKNOWN. La Tw mínima del día queda parcial.
            d["sin_tw"] = d.get("sin_tw", 0) + 1
            if pr is not None and pr > 0:
                d["nieve_unk"] = True
            continue
        d["tw_min"] = tw if d["tw_min"] is None else min(d["tw_min"], tw)
        if pr is not None and pr > 0 and tw <= 0.5:
            slr = 12 if tw <= -5 else 10 if tw <= -2 else 7 if tw <= 0 else 5
            d["nieve_cm"] += pr * slr / 10.0

    def tw_dia(v):
        if v["tw_min"] is None or v.get("sin_tw"):
            return {"tw_min": "UNKNOWN",
                    **({"tw_min_parcial": round(v["tw_min"], 1)} if v["tw_min"] is not None else {})}
        return {"tw_min": round(v["tw_min"], 1)}

    return {"estado": "OK", "zs": zs,
            "dias": {k: {"nieve_cm": "UNKNOWN" if v.get("sin_precip") or v.get("nieve_unk") else round(v["nieve_cm"], 1),
                         **tw_dia(v), "horas": v["horas"],
                         **({"horas_sin_precipitacion": v["sin_precip"]} if v.get("sin_precip") else {}),
                         **({"horas_sin_tw": v["sin_tw"]} if v.get("sin_tw") else {})}
                     for k, v in dias.items()}}


def cubeta_punto(sample: dict, doc: dict, tmin_modelo: float | None, nubes_pct: float | None,
                 viento700_ms: float | None, inversion_modelo_c: float | None = None) -> dict:
    """Mínima de cubeta: OK en puntos calibrables, EN_CONTRASTE en candidatos, NO_APLICA en el resto.

    inversion_modelo_c: inversión que ya trae el perfil del modelo (T850 − T a 2 m, si es positiva). Se descuenta
    del descenso de cubeta para no contarla dos veces (HIPÓTESIS: descuento uno a uno)."""
    cpi = sample.get("cpi")
    if cpi is None or cpi < oro.CUBETA_CPI_MIN:
        return {"estado": "NO_APLICA", "cpi": cpi}
    if not (sample.get("cubeta_calibrable") or sample.get("cuenca") or sample.get("cubeta_candidata")):
        return {"estado": "NO_APLICA", "cpi": cpi}
    r = oro.tmin_cubeta(tmin_modelo, cpi, nubes_pct, viento700_ms, doc)
    if r["estado"] == "OK" and inversion_modelo_c is not None and inversion_modelo_c > 0:
        dt = max(0.0, r["dt_aplicado"] - inversion_modelo_c)
        r = {**r, "dt_aplicado": round(dt, 1), "tmin_est": round(tmin_modelo - dt, 1),
             "inversion_descontada_c": round(min(inversion_modelo_c, r["dt_aplicado"]), 1)}
    if r["estado"] == "OK" and sample.get("cubeta_candidata") and not sample.get("cubeta_calibrable"):
        r["estado"] = "EN_CONTRASTE"
    return {**r, "cpi": cpi}


def hielo_por_niebla(t: float | None, hr: float | None) -> bool | None:
    if t is None or hr is None:
        return None
    return t <= 0.0 and hr >= NIEBLA_HR_MIN


def escarcha_o_niebla(t: float | None, td: float | None) -> bool | None:
    """T ≤ 0 °C y saturación sobre hielo (e(Td) ≥ e_i(T), Magnus sobre hielo) o HR sobre agua ≥ NIEBLA_HR_MIN."""
    if t is None or td is None:
        return None
    if t > 0.0:
        return False
    e = 6.112 * math.exp(17.62 * td / (243.12 + td))
    ei = 6.112 * math.exp(22.46 * t / (272.62 + t))
    ew = 6.112 * math.exp(17.62 * t / (243.12 + t))
    return e / ei >= 1.0 or 100.0 * e / ew >= NIEBLA_HR_MIN


def selftest() -> None:
    doc = {"modelo": {"U_ref_ms": 14.0}, "cubeta": {"cpi_ref_das": 2.9, "dtmax_ref_c": 20.0}}
    s = {"p_oro_mmh": [3.0] * 8 + [0.0] * 8, "abrigo_grados": [12.0] * 8 + [2.0] * 8, "barrera_m": [500.0] * 16}
    f = factores(s, doc, 0.0, 50.4)            # 14 m/s de barlovento: realce
    assert f["estado"] == "OK" and f["A"] > 1 and f["B"] == f["A"]
    f = factores(s, doc, 270.0, 50.4)          # sotavento con flujo: sombra
    assert f["A"] == 1.0 and f["B"] == SOMBRA_FACTOR and not f["en_tope"]
    assert factores(s, doc, None, 50.0)["estado"] == "UNKNOWN"
    assert k_abrigo(s, 0.0) == K_ABRIGO["abrigado"] and k_abrigo(s, 270.0) == K_ABRIGO["expuesto"]
    assert k_abrigo({}, 0.0) is None
    assert columna_valida([{"zs": 2100}, {"zs": 1250}, {"zs": 1600}], 1800)["zs"] == 1600
    assert columna_valida([{"zs": 2100}], 1500) is None
    r = relleno_determinista({"time": ["2026-12-23T10:00"], "temperature_2m": [-3.0],
                              "relative_humidity_2m": [95.0], "precipitation": [1.0]}, 1750, 1800)
    assert r["estado"] == "OK" and r["dias"]["2026-12-23"]["nieve_cm"] > 0
    assert relleno_determinista({}, 1500, 1900)["estado"] == "NO_APLICA"
    assert hielo_por_niebla(-1.0, 97.0) is True and hielo_por_niebla(None, 97.0) is None
    c = cubeta_punto({"cpi": 2.9, "cubeta_candidata": True}, doc, -2.0, 0.0, 3.0)
    assert c["estado"] == "EN_CONTRASTE" and c["tmin_est"] < -2.0
    assert cubeta_punto({"cpi": 0.5}, doc, -2.0, 0.0, 3.0)["estado"] == "NO_APLICA"
    cal = calibrar_k_abrigo([{"abrigo_clase": "expuesto", "v700_kmh": 70.0, "cerrado_por_viento": True}] * 40)
    assert cal["expuesto"]["estado"] == "AJUSTADO" and cal["abrigado"]["estado"] == "INSUFICIENTE"
    print("relieve_prevision selftest OK")


if __name__ == "__main__":
    selftest()
