# GEO-05 E5 · Reconstrucción forense de la campaña de innivación (23-nov → 1-dic-2026)

Experimental, en sombra. No es un aviso oficial ni modifica ningún aviso. **No se han encontrado periodos de producción observados con fecha y hora en ninguna de las nueve estaciones**, así que el contraste entre producción observada y ventanas previstas queda **PENDIENTE**. Lo que sí se puede contrastar es la **meteorología**: lo que los modelos preveían frente a lo que midieron las estaciones.

**Datos:**
- Script: `scripts/geo05_forense.py`.
- Datos: `docs/datos/innivacion/forense-nov2026/` (`noches-modelos.csv`, `noches-xema.csv`, `evidencias.csv`).

## 1. Clases de evidencia (nunca se mezclan)

| Evidencia | Tratamiento | Estado en este periodo |
|---|---|---|
| Observación meteorológica | Instrumental | XEMA: 5 estaciones de la Cerdanya catalana, noches del 23 al 30. Noche del 1-dic aún no publicada: UNKNOWN. Sin datos abiertos de SMA ni Météo-France aquí |
| Webcams históricas | Visual | UNKNOWN: sin archivo accesible y sin captura propia |
| Comunicados de estaciones | Operativa declarada | Solo indirecta: fechas de apertura anunciadas (Les Angles 27-nov; Font-Romeu, Pyrénées 2000, Cambre d'Aze y Formiguères 4-dic; Porté 5-dic). Ningún parte de producción con fecha |
| Observación sobre el terreno | Testimonial | La producción intensiva en Masella, Font-Romeu y Les Angles que menciona el titular **no consta** en los documentos del Proyecto con día, hora ni lugar: PENDIENTE (F06) |
| Reanálisis o análisis | Reconstrucción retrospectiva | Previous Runs, día 0 |
| Pronóstico emitido antes | Pronóstico congelado | Previous Runs D-1 y D-3, más dos previsiones archivadas en el Proyecto (F01, F02) |

La reconstrucción retrospectiva **no** se usa como si fuera una previsión: evaluaría el modelo con información que no tenía, lo que introduce sesgo de anticipación.

## 2. Resultado meteorológico

Horas nocturnas (17–09 UTC, 16 h) con Tw ≤ −2 °C. Mediana de 4 modelos a 2.300 m en La Molina, frente a la Tosa d'Alp (XEMA ZD, 2.478 m):

| Noche | Tosa observada | Reconstrucción | D-1 | D-3 |
|---|---|---|---|---|
| 23 | 16 | 16 | 16 | 16 |
| 24 | 14 | 15 | 9 | 14 |
| 25 | 16 | 16 | 16 | 16 |
| 26 | 16 | 16 | 16 | 16 |
| 27 | 10 | 16 | 16 | 16 |
| **28** | **0** (mín. +2,7 °C) | 12 | 15 | 15 |
| **29** | **0** (mín. −1,9 °C) | 11 | 12 | 9 |
| 30 | 16 | 16 | 16 | 15 |
| 1-dic | UNKNOWN | 16 | 16 | 16 |

**Hallazgo 1 · inversión no resuelta (noches del 28 y 29).**
- En las cimas, la Tosa, Malniu (2.230 m) y Cadí Nord (2.143 m) dieron 0 h favorables.
- En el fondo, Das (1.097 m) sumó 10 y 5 h, y Puigcerdà 0 h. Es una capa cálida en altura sobre una cubeta fría en el fondo.
- Todas las fuentes de modelo preveían 9–15 h favorables en la cota alta, incluida la reconstrucción retrospectiva.
- En la cota baja (Masella, 1.700 m), la reconstrucción y el D-1 daban 0 h, mientras el fondo observaba frío.
- La reducción a cota con gradiente fijo, la que usan Previous Runs y el panel por cotas de Fase C, **invierte la estructura vertical** en estas noches: se equivoca por arriba y por abajo.

**Hallazgo 2 · la previsión archivada del 26-nov (F01) acertó el régimen y falló el calendario.**
- F01 situaba las noches sin ventana el 30-nov → 1-dic y el 2 → 3-dic.
- En la Tosa, las noches sin ventana fueron las del 28 y 29, y la del 30 fue plenamente favorable (16 h).
- El modelo de cubeta de Das (F02) anticipaba ventanas en la base y dificultad en la cota alta bajo la inversión. Coincide cualitativamente con lo observado (Das frío, Tosa templada), pero no se puede puntuar sin una estación en el Pla de Masella.

**Error medio absoluto (h por noche, 8 noches, 1 punto):** reconstrucción 3,8; D-1 4,8; D-3 3,9. Con ocho noches en un solo punto **no se demuestra habilidad**: es una muestra anecdótica.

## 3. Qué cambia en el método

1. **E3 (perfil vertical del modelo) es la vía correcta,** pero no está verificado. Siguiente prueba: reconstruir con perfiles en niveles de presión las noches del 28 y 29 en la Tosa y en Das. Hace falta archivar perfiles, porque Previous Runs no los sirve.
2. **No usar el gradiente fijo en noches anticiclónicas** con T850 alta. Marcarlas como «inversión probable» y bajar la confianza en la cota alta.
3. **Producción observada:** pedir partes de nieve archivados a las estaciones (solicitudes de §6 del inventario) y fijar con fecha, franja y punto las observaciones de campo del titular (F06).
4. **Activar la captura de pronósticos (NWP_CAPTURE)** cuando pase su prueba real. Sin ella, todo forense depende de Previous Runs, que solo da superficie.

## 4. Límites

- Previous Runs sirve solo T y Td a 2 m reducidas a cota con gradiente fijo.
- Solo hay observación en la vertiente catalana.
- Las cotas de análisis (1.700/2.000/2.300 m) son niveles de estudio, no ubicaciones de cañones.
- La Tosa es una cima expuesta y no representa una pista concreta.
