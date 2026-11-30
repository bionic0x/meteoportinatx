# SEPI-GEO-05: producción de nieve (protocolo borrador v0.1, **sin congelar**)

**Objetivo:** medir si las ventanas previstas de innivación (panel «Snowmaking Potential», NWP experimental a 10 días)
anticipan las **condiciones observadas** de producción y, con datos de las estaciones, la **producción real**.

## 1. Dos niveles de verdad (no se mezclan)
| Nivel | Verdad | Disponibilidad |
|---|---|---|
| N1, meteorológico | Horas seguidas de Tw observada ≤ −2, −4 y −6 °C en estaciones A (y B3) a la cota de la estación de esquí | Disponible (XEMA y Météo-France), sujeto a QC |
| N2, operativo | Horas de producción declaradas por la estación (por sector y noche), con caudal o volumen si existe | **Requiere la cooperación de cada estación** (`INNIVACION-INVENTARIO.md`) |

## 2. Predicción evaluada
Fracción cruda de miembros, por familia y conjunto, de ≥ 4 h seguidas de Tw ≤ umbral en la noche (17–09 UTC),
con antelación D+1 a D+9. Se toma siempre de la **captura prospectiva congelada** (NWP-05), nunca recalculada
después.

## 3. Métricas (pre-registradas)
- **Puntuación de Brier** y su descomposición (fiabilidad, resolución e incertidumbre) por umbral y antelación.
- **Skill score** frente a la climatología de la misma noche (2015–2025) y frente a la persistencia.
- **Diagrama de fiabilidad**, con al menos 30 noches por intervalo; si no se llega, no se publica.
- **Separación por familia:** no se pondera ninguna familia por estos resultados hasta la verificación
  independiente.

## 4. Requisitos previos
- Captura prospectiva activa (NWP_CAPTURE), con al menos una temporada.
- QC de las estaciones B (OBS-03) si se usan.
- Cuando haya acuerdo con las estaciones, datos de producción con permiso y atribución.

## 5. Límites declarados
Las ventanas usan un gradiente fijo y no ven las inversiones. Una ventana fallida en el fondo de la cubeta puede
ser un acierto en la ladera. Por eso el análisis se estratifica por posición topográfica (GEO-01b).
