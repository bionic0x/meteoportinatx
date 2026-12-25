"""ALICE-31: sensibilidad de la escorrentía a la obra de la UA-06PO (sin red, sin dependencias).

Compara dos superficies con el coeficiente de escorrentía de la Instrucción 5.2-IC,
el mismo método que usa el proyecto de urbanización. Solo da cambios RELATIVOS:
no es una previsión de caudal, no modela cauces, puentes ni tubos, y no es un aviso.
"""
import argparse
import json
import math

# Umbral de escorrentía P0 (mm). PINAR: valor impreso en el proyecto para la cuenca C-1 (pág. 41 de 51).
# No consta si incluye el coeficiente corrector regional; aplicarlo a otras cuencas es un SUPUESTO.
# El resto son SUPUESTOS de sensibilidad, no medidas: de tierra desnuda a asfalto.
P0_PINAR = 30.8
P0_OBRA = {"tierra_suelta": 15.0, "tierra_compactada": 8.0, "asfalto": 2.0}

# Hectáreas. "obra" sale de Sentinel-2 (umbral central; rango total 2,2-2,9 ha) y del relieve de 2024.
CUENCAS = {
    "barranco_C1": {"total": 2.70, "obra": 0.43},
    "torrente_principal": {"total": 210.1, "obra": 2.26},
}
LLUVIAS_MM = (40, 60, 100, 150, 255)


def coeficiente(pd_mm, p0_mm):
    """C de la 5.2-IC. Cero si la lluvia diaria no supera el umbral."""
    if not (math.isfinite(pd_mm) and math.isfinite(p0_mm)) or pd_mm < 0 or p0_mm <= 0:
        raise ValueError("lluvia o umbral no válidos")
    x = pd_mm / p0_mm
    return 0.0 if x <= 1 else (x - 1) * (x + 23) / (x + 11) ** 2


def cambio(cuenca, pd_mm, p0_obra, p0_antes=P0_PINAR):
    """Coeficiente medio antes y después, y aumento relativo (None si antes era cero)."""
    total, obra = cuenca["total"], cuenca["obra"]
    if not 0 <= obra <= total or total <= 0:
        raise ValueError("superficies no válidas")
    antes = coeficiente(pd_mm, p0_antes)
    despues = ((total - obra) * antes + obra * coeficiente(pd_mm, p0_obra)) / total
    return {"C_antes": round(antes, 4), "C_despues": round(despues, 4),
            "aumento_pct": round(100 * (despues / antes - 1), 1) if antes > 0 else None}


# Superficies del plano AI-06 (oct. 2021) que vierten a cada cuenca según el relieve de 2024, en m2.
UA06_M2 = {
    "barranco_C1": {"calles": 1177, "E-P2": 0, "E-U2": 0, "EQ-MD": 28},
    "torrente_principal": {"calles": 5894, "E-P2": 743, "E-U2": 13682, "EQ-MD": 1815},
}
# Fracciones (edificio, jardín) impresas en el plano; el resto puede pavimentarse o no.
PARCELAS = {"E-P2": (0.298, 0.340), "E-U2": (0.35, 0.40), "EQ-MD": (0.50, 0.20)}
P0_JARDIN = 20.0                # SUPUESTO
RETENCION_SUDS_MM = 25.0        # SUPUESTO: lámina retenida sobre lo impermeable


def superficies(cuenca, escenario):
    """Lista de (m2, P0, lámina retenida) que sustituye al pinar. El resto de la cuenca no cambia."""
    a = UA06_M2[cuenca]
    if escenario == "pinar":
        return []
    if escenario == "obra_actual":
        # Sentinel-2: lo alterado fuera de las calles se trata como tierra compactada.
        resto = max(CUENCAS[cuenca]["obra"] * 1e4 - a["calles"], 0)
        return [(a["calles"], P0_OBRA["asfalto"], 0.0), (resto, P0_OBRA["tierra_compactada"], 0.0)]
    if escenario not in ("construido", "construido_con_suds"):
        raise ValueError("escenario desconocido")
    ret = RETENCION_SUDS_MM if escenario == "construido_con_suds" else 0.0
    duro = P0_OBRA["asfalto"]
    r = [(a["calles"], duro, ret)]
    for n, (edificio, jardin) in PARCELAS.items():
        r += [(a[n] * (1 - jardin), duro, ret), (a[n] * jardin, P0_JARDIN, 0.0)]
    return r


def lamina(p_mm, p0_mm):
    """Escorrentía del episodio (mm) por el método del número de curva, en función de P0."""
    return 0.0 if p_mm <= p0_mm else (p_mm - p0_mm) ** 2 / (p_mm + 4 * p0_mm)


def volumen(cuenca, escenario, p_mm):
    """Metros cúbicos de escorrentía del episodio en la cuenca entera."""
    total = CUENCAS[cuenca]["total"] * 1e4
    partes = superficies(cuenca, escenario)
    resto = total - sum(m for m, _, _ in partes)
    if resto < 0:
        raise ValueError("las superficies superan la cuenca")
    return sum(m * max(lamina(p_mm, p0) - ret, 0.0) for m, p0, ret in [*partes, (resto, P0_PINAR, 0.0)]) / 1000


ESCENARIOS = ("obra_actual", "construido", "construido_con_suds")


def urbanizacion():
    r = {}
    for c in UA06_M2:
        r[c] = {}
        for p in LLUVIAS_MM:
            base = volumen(c, "pinar", p)
            r[c][str(p)] = {"pinar_m3": round(base), **{
                e: {"extra_m3": round(volumen(c, e, p) - base),
                    "aumento_pct": round(100 * (volumen(c, e, p) / base - 1), 1)} for e in ESCENARIOS}}
    return r


def informe():
    return {
        "schema": "alice31-escorrentia/1", "operational": False, "physical_validation": False,
        "metodo": "coeficiente de escorrentía 5.2-IC, media ponderada por superficie",
        "p0_pinar_mm": P0_PINAR, "p0_obra_mm_SUPUESTO": P0_OBRA, "cuencas_ha": CUENCAS,
        "resultados": {n: {s: {str(p): cambio(c, p, p0) for p in LLUVIAS_MM} for s, p0 in P0_OBRA.items()}
                       for n, c in CUENCAS.items()},
        "urbanizacion_m3_SUPUESTO": urbanizacion(), "ua06_m2": UA06_M2,
        "p0_jardin_mm_SUPUESTO": P0_JARDIN, "retencion_suds_mm_SUPUESTO": RETENCION_SUDS_MM,
        "no_incluye": ["velocidad y tiempo de concentración", "arrastre de tierra", "drenaje construido",
                       "abertura bajo el puente de la C-733 (UNKNOWN)", "saturación previa del suelo"],
    }


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(informe(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
