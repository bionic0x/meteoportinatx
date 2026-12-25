"""ALICE-37: caudal estimado del 12-10-2025 a partir de la lluvia horaria (sin red, sin dependencias).

Número de curva acumulado más hidrograma unitario triangular. Es una reconstrucción con
SUPUESTOS y sin aforo: no es una medida, ni una previsión, ni un aviso.
"""
import argparse
import json
import math

try:
    from alice31_escorrentia import P0_OBRA, P0_PINAR, lamina
except ImportError:  # importado como paquete
    from scripts.alice31_escorrentia import P0_OBRA, P0_PINAR, lamina

# Estación B908X (Sant Joan de Labritja). Transcripción SECUNDARIA (tutiempo.net), no original de AEMET.
# (día de octubre de 2025, hora final publicada): mm. Las horas ausentes figuran como 0 en la fuente.
# Huso horario SIN VERIFICAR.
LLUVIA = {
    (10, 19): 6.8, (10, 20): 10.8, (10, 21): 4.6, (10, 23): 2.4, (10, 24): 2.2,
    (11, 1): 1.6, (11, 2): 2.0, (11, 5): 0.6, (11, 6): 4.8, (11, 7): 6.0, (11, 8): 4.0, (11, 9): 4.6,
    (11, 10): 1.2, (11, 16): 0.2, (11, 18): 24.8, (11, 19): 18.8, (11, 20): 0.2,
    (12, 9): 57.4, (12, 10): 11.2, (12, 11): 0.6, (12, 12): 0.8, (12, 13): 0.2,
}
# La prensa da 183 mm de jueves a domingo; la serie horaria empieza el viernes y suma 165,8.
LLUVIA_DIA_9_MM = 17.2          # SUPUESTO: diferencia entre ambas cifras
# Superficie (ha), recorrido más largo (km) y pendiente media, del MDT50cm de 2024.
CUENCAS = {"torrente_en_puente": (179.7, 3.75, 0.081), "ladera_en_socavon": (4.53, 0.52, 0.091),
           "calle_y_ladera_sur": (11.94, 0.716, 0.261)}
# Calles y parcelas PROYECTADAS que vierten a la ladera según el relieve de 2024, sin contar dos veces los solapes.
# Que estén ya asfaltadas o compactadas en su totalidad es un SUPUESTO.
OBRA_LADERA_M2 = {"asfalto": 3027, "tierra_compactada": 11066}
P0_PINAR_RANGO = (20.0, P0_PINAR, 50.0)     # SUPUESTO
PASOS = 12                      # pasos por hora


def serie():
    return [LLUVIA.get((d, h), 0.0) for d in (10, 11, 12) for h in range(1, 25)]


def concentracion_h(km, pendiente):
    return 0.3 * (km / pendiente ** 0.25) ** 0.76


def exceso(lluvia, p0, previa=0.0):
    """Escorrentía de cada paso (mm), con la lluvia acumulada desde `previa`."""
    total, r = previa, []
    for p in lluvia:
        r.append(lamina(total + p, p0) - lamina(total, p0))
        total += p
    return r


def repartir(lluvia, concentracion=1):
    """Pasa de horas a pasos de 5 min; `concentracion` carga más un cuarto de hora de cada hora."""
    peso = [concentracion if PASOS // 3 <= i < PASOS // 3 + PASOS // 4 else 1 for i in range(PASOS)]
    return [p * w / sum(peso) for p in lluvia for w in peso]


def hidrograma(mm, ha, tc):
    """Caudal (m3/s) por paso con hidrograma unitario triangular del SCS."""
    dt = 1 / PASOS
    tp = dt / 2 + 0.6 * tc
    tb = 2.67 * tp
    u = [i * dt / tp if i * dt <= tp else (tb - i * dt) / (tb - tp) for i in range(math.ceil(tb / dt))]
    s = sum(u)
    q = [0.0] * (len(mm) + len(u))
    for i, e in enumerate(mm):
        if e:
            for j, v in enumerate(u):
                q[i + j] += e * v / s * ha * 10 / (dt * 3600)
    return q


def pico(cuenca, p0=P0_PINAR, previa=0.0, concentracion=1, obra=False):
    ha, km, j = CUENCAS[cuenca]
    fino = repartir(serie(), concentracion)
    tc = concentracion_h(km, j)
    partes = [(ha, p0)]
    if obra:
        if cuenca != "ladera_en_socavon":
            raise ValueError("la obra solo está repartida en la ladera")
        extra = [(OBRA_LADERA_M2[k] / 1e4, P0_OBRA[k]) for k in OBRA_LADERA_M2]
        partes = [(ha - sum(a for a, _ in extra), p0), *extra]
    q = [sum(v) for v in zip(*(hidrograma(exceso(fino, p, previa), a, tc) for a, p in partes))]
    i = max(range(len(q)), key=q.__getitem__)
    return {"pico_m3s": round(q[i], 2), "hora_publicada": f"{10 + i // (24 * PASOS)} oct {i / PASOS % 24:.1f} h",
            "volumen_m3": round(sum(q) * 3600 / PASOS)}


def volumen_ladera(p_mm, p0=P0_PINAR, obra=False):
    """Metros cúbicos de un episodio en la ladera del socavón."""
    m2 = CUENCAS["ladera_en_socavon"][0] * 1e4
    if not obra:
        return m2 * lamina(p_mm, p0) / 1000
    resto = m2 - sum(OBRA_LADERA_M2.values())
    return (resto * lamina(p_mm, p0) + sum(m * lamina(p_mm, P0_OBRA[k]) for k, m in OBRA_LADERA_M2.items())) / 1000


def lluvia_equivalente(p_mm, p0=P0_PINAR):
    """Lluvia (mm) que con la obra da el volumen que `p_mm` daba con el pinar."""
    meta, a, b = volumen_ladera(p_mm, p0), 0.0, float(p_mm)
    for _ in range(60):
        m = (a + b) / 2
        a, b = (m, b) if volumen_ladera(m, p0, True) < meta else (a, m)
    return round(b, 1)


def ladera():
    return {str(p): {f"P0={p0:g}": {"pinar_m3": round(volumen_ladera(p, p0)),
                                     "con_obra_m3": round(volumen_ladera(p, p0, True)),
                                     "lluvia_equivalente_mm": lluvia_equivalente(p, p0)} for p0 in P0_PINAR_RANGO}
            for p in (40, 60, 80, 100, 150)}


def informe():
    r = {}
    for c in CUENCAS:
        r[c] = {f"P0={p0:g} previa={pr:g} concentracion={k}": pico(c, p0, pr, k)
                for p0 in P0_PINAR_RANGO for pr in (0.0, LLUVIA_DIA_9_MM) for k in (1, 4)}
    r["ladera_con_obra_SUPUESTO"] = {
        f"P0={p0:g} previa={pr:g} concentracion={k}": pico("ladera_en_socavon", p0, pr, k, True)
        for p0 in P0_PINAR_RANGO for pr in (0.0, LLUVIA_DIA_9_MM) for k in (1, 4)}
    return {"schema": "alice37-hidrograma/2", "operational": False, "physical_validation": False,
            "lluvia": "transcripción secundaria de B908X; huso sin verificar", "resultados": r,
            "ladera_por_lluvia_SUPUESTO": ladera()}


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(informe(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
