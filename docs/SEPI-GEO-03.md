# SEPI-GEO-03: validación microclimática con estaciones (protocolo borrador v0.1, **sin congelar**)

**Objetivo:** decidir con observaciones si algún descriptor de relieve (CPI actual o los candidatos de GEO-01b)
explica la **anomalía de mínima nocturna** en noches de inversión mejor que la referencia.

## 1. Pregunta pre-registrada
> En noches despejadas y en calma, ¿la anomalía de Tmin de una estación respecto a la estación libre de
> referencia de su misma cota (ΔTmin) se ordena según el descriptor? ¿Lo hace mejor que el CPI actual?

## 2. Datos
| Clase | Fuente | Uso |
|---|---|---|
| A (oficial) | XEMA (Meteocat), Météo-France horarias (Q 0/1), AEMET, SMA | Base del análisis |
| B (privada) | CYNP (T en B2) y otras redes con permiso, solo si su T está en **B3** (OBS-QC-DAVIS) | Análisis separado («solo B»); no se mezcla |
| Periodo | Inviernos 2015–2025 (diciembre a febrero) | La ventana de GEO-07 queda aparte |

## 3. Selección de noches (definida antes de mirar ΔTmin)
- Nubosidad baja: radiación de onda larga incidente o ERA5 TCC < 0,3 entre 18 y 06 UTC.
- Viento a 10 m de la estación libre de referencia < 3 m/s de media.
- Sin precipitación en la noche ni en las 12 h previas.
- La nieve en suelo se registra como covariable, no como filtro.

## 4. Métrica principal y secundarias
- **Principal:** ρ de Spearman entre el descriptor y la ΔTmin mediana por estación, con bootstrap por noches
  (IC 95 %). Gana un candidato si su ρ supera a la del CPI y los IC no se solapan.
- **Secundarias:**
  - MAE de una regresión lineal ΔTmin ~ descriptor, con validación cruzada *leave-one-station-out*;
  - estabilidad del ordenamiento entre inviernos.
- **Lo que no se hace:** elegir el umbral o la combinación después de ver los resultados. Cualquier análisis
  posterior se etiqueta como exploratorio.

## 5. Separación de resultados
- implementación;
- pruebas sintéticas;
- **observaciones reales (retrospectivo)**;
- habilidad predictiva demostrada (prospectiva, después).

Este protocolo solo produce resultados **retrospectivos**.

## 6. Puertas
1. Congelar este protocolo, con su SHA-256, antes de descargar la primera serie.
2. Revisión independiente por `academic-statistician` y `testing-reality-checker` antes de cualquier cambio en el
   motor.
3. Decisión del titular.
