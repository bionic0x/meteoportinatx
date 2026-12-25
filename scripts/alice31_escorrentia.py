"""ALICE-31: sensibilidad de la escorrentía a la obra de la UA-06PO (sin red, sin dependencias).

Compara dos superficies con el coeficiente de escorrentía de la Instrucción 5.2-IC,
el mismo método que usa el proyecto de urbanización. Solo da cambios RELATIVOS:
no es una previsión de caudal, no modela cauces, puentes ni tubos, y no es un aviso.
"""
import argparse
import json
import math

# Umbral de escorrentía P0 (mm) corregido. PINAR: valor impreso en el proyecto (pág. 42).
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


def informe():
    return {
        "schema": "alice31-escorrentia/1", "operational": False, "physical_validation": False,
        "metodo": "coeficiente de escorrentía 5.2-IC, media ponderada por superficie",
        "p0_pinar_mm": P0_PINAR, "p0_obra_mm_SUPUESTO": P0_OBRA, "cuencas_ha": CUENCAS,
        "resultados": {n: {s: {str(p): cambio(c, p, p0) for p in LLUVIAS_MM} for s, p0 in P0_OBRA.items()}
                       for n, c in CUENCAS.items()},
        "no_incluye": ["velocidad y tiempo de concentración", "arrastre de tierra", "drenaje construido",
                       "abertura bajo el puente de la C-733 (UNKNOWN)", "saturación previa del suelo"],
    }


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(informe(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
