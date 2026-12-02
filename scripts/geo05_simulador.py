#!/usr/bin/env python3
"""GEO-05 E4: simulador paramétrico acoplado (meteorología → hidráulica → producción → conservación).

    python scripts/geo05_simulador.py --entrada lab/v07/datos/innivacion.json --out lab/v07/datos/simulacion.json

**Los resultados no son probabilidades calibradas ni producción real.** Son la consecuencia aritmética de
supuestos explícitos aplicados a la Tw multimodelo de E3. Cada número de SUPUESTOS lleva su motivo; los que
proceden de fuente verificada se leen de `docs/datos/innivacion/*.csv` y nunca se escriben aquí.

Subsistemas
1. **Meteorológico** (E3): Tw, T, viento y precipitación horarios por cañón. Banda de Tw de modelos ×
   microclima. La temperatura del agua desplaza el umbral de arranque (escenario).
2. **Hidráulico**: caudal simultáneo declarado por la estación (clase A de prensa del operador) como techo de
   la suma de caudales. Si no existe: `hidraulica_UNKNOWN` y la producción queda limitada solo por máquinas,
   con esa marca. El almacenamiento no se modela (UNKNOWN: no hay volúmenes útiles verificados).
3. **Producción**: caudal por cañón q = q_nom · f(Tw), con f = 0 por encima del umbral de arranque y 1 por
   debajo de Tw_plena, lineal entre ambos. Se para con viento > V_PARO. Masa = ρw · Q · η.
   Energía = potencia de máquina · horas + energía de bombeo por m³.
4. **Conservación**: una capa producida evoluciona 24/48/72 h con fusión por grado-hora (T > 0), fusión
   radiativa diurna con el índice de radiación potencial de E2, lluvia sobre nieve, sublimación ligada al
   viento, redistribución con viento fuerte y compactación exponencial de la densidad.

Dos ámbitos, nunca mezclados:
- **muestra_osm**: solo los cañones cartografiados.
- **flota_declarada**: la muestra escalada al número oficial de cañones (supone que la muestra OSM es
  representativa de la flota: SUPUESTO marcado). Si no hay número oficial verificado: UNKNOWN.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RHO_W = 1000.0
L_F = 0.334  # MJ/kg, calor latente de fusión (constante física)

# Cada valor es SUPUESTO salvo indicación. motivo: por qué ese orden de magnitud.
SUPUESTOS = {
    "conservador": {
        "q_nom_ls": 3.0, "tw_arranque": -3.0, "tw_plena": -7.0, "agua_C": 4.0, "eta": 0.60, "rho_prod": 450.0,
        "v_paro_ms": 10.0, "kw_maquina": 22.0, "kwh_bombeo_m3": 1.0, "area_influencia_m2": 2000.0,
        "ddf_mm_C_dia": 5.0, "albedo": 0.70, "subl_mm_h_ms": 0.02, "redistrib_h": 0.010, "rho_max": 550.0, "tau_h": 36.0},
    "central": {
        "q_nom_ls": 5.0, "tw_arranque": -2.5, "tw_plena": -6.0, "agua_C": 2.5, "eta": 0.75, "rho_prod": 400.0,
        "v_paro_ms": 12.0, "kw_maquina": 22.0, "kwh_bombeo_m3": 0.7, "area_influencia_m2": 1500.0,
        "ddf_mm_C_dia": 3.5, "albedo": 0.75, "subl_mm_h_ms": 0.015, "redistrib_h": 0.005, "rho_max": 550.0, "tau_h": 48.0},
    "favorable": {
        "q_nom_ls": 8.0, "tw_arranque": -2.0, "tw_plena": -5.0, "agua_C": 1.0, "eta": 0.85, "rho_prod": 350.0,
        "v_paro_ms": 14.0, "kw_maquina": 22.0, "kwh_bombeo_m3": 0.5, "area_influencia_m2": 1000.0,
        "ddf_mm_C_dia": 2.5, "albedo": 0.85, "subl_mm_h_ms": 0.01, "redistrib_h": 0.002, "rho_max": 550.0, "tau_h": 60.0},
}
MOTIVOS = {
    "q_nom_ls": "SUPUESTO. Fabricantes TechnoAlpin/MND no publican caudal (E1); DEMACLENKO declara 12 l/s como máximo: "
                "los tres valores quedan por debajo de esa cota. Contraste (VI-D3): 6250 m³/h para 795 cañones simultáneos en "
                "Grandvalira ≈ 2,2 l/s de media; 5 y 8 l/s lo superan, así que el techo hidráulico es el que limita",
    "tw_arranque": "SUPUESTO alineado con el rango de inicio de −2 a −4 °C de la literatura citada en INNIVACION-INVENTARIO §2",
    "tw_plena": "SUPUESTO: Tw a partir de la cual el cañón trabaja a caudal nominal",
    "agua_C": "SUPUESTO: temperatura del agua; cada °C por encima de 1 °C retrasa el arranque 0,25 °C de Tw (SUPUESTO)",
    "eta": "SUPUESTO: fracción del agua que queda como nieve en pista (pérdidas por evaporación, sublimación y deriva)",
    "rho_prod": "SUPUESTO: densidad de la nieve producida recién depositada",
    "v_paro_ms": "SUPUESTO: viento en el cañón por encima del cual se detiene",
    "kw_maquina": "Ficha TechnoAlpin TR10/TT10 (21,8–22 kW, clase B) aplicada a todo cañón: el modelo real es UNKNOWN",
    "kwh_bombeo_m3": "SUPUESTO: energía de bombeo y distribución por m³ de agua (desnivel y red UNKNOWN)",
    "area_influencia_m2": "SUPUESTO: superficie sobre la que un cañón reparte su nieve (para el espesor)",
    "ddf_mm_C_dia": "SUPUESTO: factor grado-día de fusión",
    "albedo": "SUPUESTO: albedo de la nieve producida",
    "subl_mm_h_ms": "SUPUESTO: sublimación por m/s de viento y hora, escalada por el déficit de humedad",
    "redistrib_h": "SUPUESTO: fracción perdida por hora por transporte de viento con viento > 7 m/s",
    "rho_max": "SUPUESTO: densidad máxima por compactación",
    "tau_h": "SUPUESTO: constante de tiempo de compactación",
}


def f_produccion(tw, p, agua_c):
    """Fracción del caudal nominal según Tw y temperatura del agua (0..1); None si Tw desconocida."""
    if tw is None:
        return None
    desplaz = 0.25 * max(0.0, agua_c - 1.0)
    on, plena = p["tw_arranque"] - desplaz, p["tw_plena"] - desplaz
    if tw > on:
        return 0.0
    if tw <= plena:
        return 1.0
    return (on - tw) / (on - plena)


def produccion_activo(a, p, agua_c=None):
    """Serie horaria por cañón: caudal de agua (m³/h); None donde Tw es UNKNOWN.

    Con viento UNKNOWN no se puede aplicar el paro por viento: la hora se calcula sin paro y se cuenta aparte
    (`horas_viento_UNKNOWN` del resultado), nunca se da por viento nulo en silencio."""
    agua_c = p["agua_C"] if agua_c is None else agua_c
    out = []
    for i, tw in enumerate(a["tw_central"]):
        f = f_produccion(tw, p, agua_c)
        v = a["viento_ms"][i] if i < len(a["viento_ms"]) else None
        if f is None:
            out.append(None)
            continue
        if v is not None and v > p["v_paro_ms"]:
            f = 0.0
        out.append(f * p["q_nom_ls"] * 3.6)  # l/s → m³/h
    return out


def limitar_hidraulica(series, techo_m3h):
    """Escala cada hora para que la suma no supere el techo; devuelve series escaladas y horas limitadas."""
    if techo_m3h is None or not series:
        return series, 0
    n = len(series[0])
    limitadas = 0
    escalada = [list(s) for s in series]
    for i in range(n):
        tot = sum(s[i] for s in series if s[i] is not None)
        if tot > techo_m3h > 0:
            k = techo_m3h / tot
            limitadas += 1
            for s in escalada:
                if s[i] is not None:
                    s[i] *= k
    return escalada, limitadas


def conservacion(capa_swe_mm, rho0, meteo, rad_dia_mj, p, horas=(24, 48, 72), t0=None):
    """Evoluciona una capa (mm de equivalente en agua) y devuelve {h: (swe_mm, densidad, espesor_cm)}.

    meteo: lista horaria de dicts {t, tw, v, pr, iso}. Si el horizonte no alcanza h: None (UNKNOWN).
    """
    swe, res, edad = capa_swe_mm, {}, 0
    sin_dato = {"viento": 0, "precipitacion": 0, "tw": 0}
    for i, m in enumerate(meteo):
        t, v, pr = m.get("t"), m.get("v"), m.get("pr")
        if v is None:
            sin_dato["viento"] += 1
        if pr is None:
            sin_dato["precipitacion"] += 1
        if t is None:
            return {**{h: (res.get(h) if h in res else None) for h in horas}, "horas_sin_dato": sin_dato}
        fusion = p["ddf_mm_C_dia"] / 24.0 * max(0.0, t)
        hora = int(m["iso"][11:13])
        if rad_dia_mj is not None and 9 <= hora <= 15 and t > -1.0:
            fusion += rad_dia_mj / 7.0 * (1.0 - p["albedo"]) / L_F  # MJ/m² → kg/m² = mm
        if pr is not None and pr > 0 and t > 0.5:
            fusion += pr * 4.18e-3 * t / L_F
        tw = m.get("tw")
        if tw is None:
            sin_dato["tw"] += 1
        # Sublimación solo con viento y Tw conocidos: sin dato el término queda fuera y se cuenta, no se inventa.
        subl = p["subl_mm_h_ms"] * v * max(0.0, min(1.0, (t - tw) / 5.0)) if (v is not None and tw is not None) else 0.0
        swe = max(0.0, swe - fusion - subl)
        if v is not None and v > 7.0:
            swe *= (1.0 - p["redistrib_h"])
        edad += 1
        if edad in horas:
            rho = p["rho_max"] - (p["rho_max"] - rho0) * math.exp(-edad / p["tau_h"])
            res[edad] = (round(swe, 1), round(rho), round(swe / rho * 100.0, 1) if rho else None)
    return {**{h: res.get(h) for h in horas}, "horas_sin_dato": sin_dato}


def leer_oficiales():
    """Flota y caudal simultáneo verificados (clase A) desde los CSV del repositorio."""
    f = ROOT / "docs/datos/innivacion/agregados-20261130.csv"
    flota, techo, simult = {}, {}, {}
    for r in csv.DictReader(f.open(encoding="utf-8")):
        if r["verificado"] != "si" or not r["clase_evidencia"].startswith("A"):
            continue
        try:
            v = float(r["valor"])
        except ValueError:
            continue
        if r["magnitud"] == "canones":
            flota[r["dominio"]] = v
        elif r["magnitud"] == "caudal_simultaneo":
            techo[r["dominio"]] = v
        elif r["magnitud"] == "canones_simultaneos":
            simult[r["dominio"]] = v
    return flota, techo, simult


NOMBRE = {"masella": "Masella", "grandvalira": "Grandvalira", "la-molina": "La Molina", "ordino-arcalis": "Ordino Arcalís",
          "pal-arinsal": "Pal Arinsal", "font-romeu": "Font-Romeu", "les-angles": "Les Angles", "formigueres": "Formiguères",
          "porte-puymorens": "Porté-Puymorens"}


def mediana(vals):
    v = sorted(x for x in vals if x is not None)
    if not v:
        return None
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def techo_ambito(techo, n_canones, simultaneos):
    """Techo de caudal para un ámbito: prorrateado si el dominio declara cuántos cañones abastece a la vez (VI-D3)."""
    if techo is None:
        return None
    if simultaneos:
        return techo * min(1.0, n_canones / simultaneos)
    return techo


def simular(D, flota_of, techo_of, simult_of=None):
    simult_of = simult_of or {}
    tiempos = D["tiempos"]
    out = {"tiempos": tiempos, "escenarios": {}, "supuestos": SUPUESTOS, "motivos": MOTIVOS}
    for esc, p in SUPUESTOS.items():
        por_est = {}
        for slug, nombre in NOMBRE.items():
            act = [a for a in D["activos"] if a["estacion"] == slug]
            if not act:
                por_est[slug] = {"estado": "UNKNOWN", "motivo": "sin cañones cartografiados: no se simula (no es cero)"}
                continue
            series = [produccion_activo(a, p) for a in act]
            n_of = flota_of.get(nombre)
            techo = techo_of.get(nombre)
            res = {}
            for ambito, factor in (("muestra_osm", 1.0), ("flota_declarada", (n_of / len(act)) if n_of else None)):
                if factor is None:
                    res[ambito] = {"estado": "UNKNOWN", "motivo": "sin número oficial verificado de cañones"}
                    continue
                esc_series = [[(x * factor if x is not None else None) for x in s] for s in series]
                techo_a = techo_ambito(techo, len(act) * factor, simult_of.get(nombre))
                lim, horas_lim = limitar_hidraulica(esc_series, techo_a)
                if ambito == "muestra_osm":
                    lim_muestra = lim
                agua = sum(x for s in lim for x in s if x is not None)
                horas_unk = sum(1 for s in series for x in s if x is None)
                horas_marcha = sum(1 for s in series for x in s if x)  # cañón-hora con caudal > 0 (muestra)
                masa_t = agua * RHO_W * p["eta"] / 1000.0
                swe_m3 = masa_t
                vol_nieve = masa_t * 1000.0 / p["rho_prod"]
                energia = horas_marcha * factor * p["kw_maquina"] + agua * p["kwh_bombeo_m3"]
                area = len(act) * factor * p["area_influencia_m2"]
                res[ambito] = {
                    "agua_m3": round(agua), "masa_nieve_t": round(masa_t), "equivalente_agua_m3": round(swe_m3),
                    "volumen_nieve_m3": round(vol_nieve), "energia_MWh": round(energia / 1000.0, 1),
                    "espesor_medio_cm": round(vol_nieve / area * 100.0, 1) if area else None,
                    "canones": round(len(act) * factor), "factor_escala": round(factor, 2),
                    "horas_limitadas_hidraulica": horas_lim,
                    "hidraulica": (("techo %.0f m3/h" % techo_a) + (" (prorrateado de %.0f por %d/%d cañones simultáneos)"
                                   % (techo, round(len(act) * factor), simult_of[nombre]) if simult_of.get(nombre) else "")
                                   if techo else "hidraulica_UNKNOWN"),
                    "horas_viento_UNKNOWN": sum(1 for a in act for i, x in enumerate(a["tw_central"])
                                                if x is not None and (i >= len(a["viento_ms"]) or a["viento_ms"][i] is None)),
                    "canon_horas_tw_UNKNOWN": horas_unk,
                    "representatividad": "muestra" if factor == 1.0 else "SUPUESTO: muestra OSM representativa de la flota"}
            # conservación: capa media producida por la muestra, desde el final de su primera ventana
            ret = {}
            ini = None
            for i in range(len(tiempos)):
                activos_on = sum(1 for s in series if s[i])
                if activos_on and ini is None:
                    ini = i
                if ini is not None and not activos_on:
                    break
            fin = i if ini is not None else None
            if fin is not None and res["muestra_osm"].get("espesor_medio_cm") is not None:
                # Con el techo hidráulico aplicado (VI-D4, D4-02): la capa sale de la serie limitada, no de la libre.
                capa_swe = sum(x for s in lim_muestra for x in s[ini:fin] if x) * RHO_W * p["eta"] / (len(act) * p["area_influencia_m2"])
                meteo_med = []
                for i in range(fin, len(tiempos)):
                    def med(k, i=i):
                        return mediana(a[k][i] for a in act if a.get(k))
                    meteo_med.append({"iso": tiempos[i], "t": med("t_central"), "tw": med("tw_central"),
                                      "v": med("viento_ms"), "pr": med("precip_mm")})
                rad = mediana(a.get("rad21dic") for a in act)
                c = conservacion(capa_swe, p["rho_prod"], meteo_med, rad, p)
                ret = {"capa_inicial_swe_mm": round(capa_swe, 1), "inicio": tiempos[fin] if fin < len(tiempos) else None,
                       "ventana_produccion": [tiempos[ini], tiempos[fin - 1]],
                       "horas_sin_dato": c["horas_sin_dato"],
                       "nota": "Capa media repartida: las pérdidas son absolutas (mm) y una capa fina desaparece "
                               "antes; usar perdida_mm para comparar escenarios (VI-D4, D4-01).",
                       **{f"{h}h": ({"swe_mm": c[h][0], "densidad": c[h][1], "espesor_cm": c[h][2],
                                     "perdida_mm": round(capa_swe - c[h][0], 1),
                                     "retenido_pct": round(100.0 * c[h][0] / capa_swe, 1) if capa_swe else None}
                                    if c[h] else "UNKNOWN (fuera del horizonte o sin dato)") for h in (24, 48, 72)}}
            else:
                ret = {"estado": "sin ventana de producción en el horizonte para este escenario"}
            por_est[slug] = {"estado": "OK", **res, "conservacion": ret}
        out["escenarios"][esc] = por_est
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--entrada", default=str(ROOT / "lab/v07/datos/innivacion.json"))
    ap.add_argument("--out", default=str(ROOT / "lab/v07/datos/simulacion.json"))
    a = ap.parse_args(argv)
    D = json.loads(Path(a.entrada).read_text(encoding="utf-8"))
    flota, techo, simult = leer_oficiales()
    out = simular(D, flota, techo, simult)
    fuente = Path(a.entrada).resolve()
    out.update(emitido_utc=D["emitido_utc"], fuente_meteo=str(fuente.relative_to(ROOT)) if fuente.is_relative_to(ROOT) else fuente.name, clase="EXPERIMENTAL (sombra)",
               advertencias=["Resultados de supuestos explícitos, no probabilidades calibradas ni producción real",
                             "Capacidad nominal no es producción efectiva; producción acumulada no es espesor esquiable",
                             "Estaciones sin cañones OSM: UNKNOWN, no cero",
                             "Almacenamiento de agua no modelado (sin volúmenes útiles verificados)"])
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for esc, d in out["escenarios"].items():
        for s in ("masella", "grandvalira"):
            print(esc, s, {k: d[s][k] for k in ("muestra_osm", "flota_declarada", "conservacion")})
    return 0


if __name__ == "__main__":
    sys.exit(main())


