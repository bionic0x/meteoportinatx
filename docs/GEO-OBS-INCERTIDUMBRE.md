# Incertidumbre de la nieve óptica en la 0.8.0

Qué sabemos, qué no y cuánto puede variar en cuatro líneas: `FSC_TCD_CLD_QA`, `SCL_NATIVE`, `NDSI` y `STAC_METADATA`.
Es un diagnóstico de investigación: **no mide la exactitud**, porque no hay una medida independiente de la nieve real con la que comparar, y no es un aviso.

- Informe: `docs/datos/geo-obs/uncertainty-optical-snow-20261224.json`. Se genera solo con archivos versionados.
- Cifras y citas externas: `docs/datos/geo-obs/uncertainty-sources-20261224.json`.
- Comprobar que coincide: `python scripts/geo_obs_uncertainty.py --check`.

## Tres componentes que no se suman

1. **Falta de datos.** Con nubes o mala calidad no sabemos qué hay. El valor real está entre `observado / total` (nada de lo que falta cumple) y `(observado + desconocido) / total` (todo cumple). Sin ninguna celda útil, el valor sobre lo observado queda vacío, no en cero.
2. **Cambio entre adquisiciones.** La unidad es la pasada del satélite, no el píxel: miles de píxeles vecinos de una misma imagen no son miles de pruebas. Se da el mínimo y el máximo. No hay intervalo de confianza.
3. **Error radiométrico.** Cuánto movería el NDSI (índice de nieve calculado con las bandas B03, verde, y B11, infrarrojo) un error dado en cada banda.

Responden a preguntas distintas. El informe no las combina y deja la exactitud vacía.

## Resultados

### FSC, arbolado y calidad (`FSC_TCD_CLD_QA`)

FSC es el porcentaje de suelo cubierto de nieve. Hay seis recibos (tres estaciones, 7 y 15-12-2026), pero solo **dos pasadas**.

| Estación | Fecha | Área válida, toda calidad | Área válida, calidad alta o media | FSC medio sin determinar, calidad alta o media |
|---|---|---|---|---|
| Grandvalira | 7-12 | 98,5 % | 47,7 % | 52,3 puntos |
| Grandvalira | 15-12 | 100 % | 47,6 % | 52,4 puntos |
| La Molina | 7-12 | 99,2 % | 34,5 % | 65,5 puntos |
| La Molina | 15-12 | 99,5 % | 33,2 % | 66,8 puntos |
| Masella | 7-12 | 99,7 % | 23,9 % | 76,1 puntos |
| Masella | 15-12 | 99,7 % | 23,1 % | 76,9 puntos |

- La última columna es la anchura del intervalo posible si solo se acepta calidad alta o media. Los recibos no guardan el FSC medio, así que no sabemos dónde cae dentro de ese intervalo.
- Aceptar toda calidad cubre casi toda el área, pero incluye píxeles que el proveedor marca como de calidad baja o mínima.
- La corrección por arbolado (FSC en el suelo menos FSC sobre las copas), con toda calidad, va de 0,01 a 1,26 puntos de media según estación y fecha. Es el tamaño de un ajuste, no su error.

Lo que dice el proveedor:

- La **presencia** de nieve acertó en el 94 % de 1.414 comparaciones con estaciones; no detectó nieve en el 6,7 % de los casos que la tenían (informe de calidad HRSI 2.0, 15-06-2023, p. 21).
- En la tesela T31TCH, la de Grandvalira, el acierto entre nieve y suelo, sin nubes, fue de 0,95 a 1,00 en diez escenas de 2019-2020 (mismo informe, p. 25). Varias casi no tenían nieve, así que acertar era fácil: la concordancia corregida por azar (kappa) va de 0 a 0,94. La referencia era otra clasificación de imagen, no medidas de campo.
- La exactitud del **porcentaje** no se evaluó fuera del bosque, y el ajuste por arbolado solo de forma marginal. La evaluación independiente de la versión actual está anunciada, sin publicar (documento de algoritmo 1.3, 15-09-2026, p. 47).
- El valor absoluto tiene «high uncertainties», y en laderas en sombra con nieve detectada se fija en 100 % (manual de usuario 1.3, 15-09-2026, p. 22).

El informe HRSI evalúa la versión anterior del producto. No trasladamos sus cifras a nuestros datos.

### Clase de nieve de Sentinel-2 (`SCL_NATIVE`)

Compara la clase 11 (nieve) con la máscara SNW del mismo producto. Es coherencia interna, no acierto.

- Conjunto: 30.000 celdas, 5.397 sin dato útil. Desacuerdo entre **2,6 % y 20,6 %**; fracción de nieve entre 30,3 % y 48,3 %.
- Siete pasadas, seis con datos: el desacuerdo sobre lo observado va de **0 % a 17,2 %**.
- La pasada del 4-01-2025 no tiene ninguna celda útil: su intervalo es de 0 a 100 %.
- Las pasadas cambian de lugar, estación del año y versión de procesado; el rango mezcla todo eso.

El informe oficial Sentinel-2 L2A de diciembre de 2026 evalúa nubes sobre productos nevados en un solo sitio, Yakutsk: acierto equilibrado del 79 % (p. 28). No evalúa la clase de nieve.

### NDSI

- Piloto del 15-12-2026: 3 de 100 celdas con NDSI ≥ 0,4, sin celdas perdidas. Son 4 hectáreas, no una estación.
- **Error radiométrico de nuestras celdas: UNKNOWN.** El informe oficial (OMPC.CS.DQR.002.11-2026, 9-12-2026, tabla 2, p. 10) da un ajuste por satélite y sitio para **todas las bandas juntas**. Los valores por banda solo aparecen como puntos en gráficos, y ningún sitio de referencia tiene nieve. Tampoco están versionadas las reflectancias de nuestras celdas.
- Como ejercicio, el informe JSON aplica esos ajustes de Sentinel-2C a reflectancias **supuestas**. Con NDSI de 0,4 y reflectancia verde de 0,4, y errores independientes entre bandas:

| Ajuste usado | Error del NDSI |
|---|---|
| Gobabeb (desierto) | ±0,02 |
| Requisito de la misión | ±0,04 |
| La Crau (vegetación) | ±0,08 |
| Railroad Valley (lago seco) | ±0,09 |

El resultado depende del sitio elegido, y por eso no damos uno. La relación entre los errores de ambas bandas tampoco está publicada; el JSON muestra los casos −1, 0 y 1 y el rango extremo.

### Catálogo (`STAC_METADATA`)

STAC y OData son dos catálogos del mismo proveedor. Desde ahora `scripts/geo_obs_catalogue_crosswalk.py` compara también huella y fechas:

- **Huella:** iguales si cada vértice tiene otro a menos de 0,00001 grados (cerca de 1 m; el píxel mide 20 o 60 m). Si solo coincide el rectángulo exterior, se dice.
- **Fechas:** inicio y fin, con 1 segundo de margen.
- **Ausencias:** se cuentan aparte. Nunca cuentan como iguales ni como distintas.

Ejecución real del 24-12-2026 (`catalogue-geometry-crosswalk-20261224.json`, recibo `07f8dce5…`):

- OData devolvió los 24 productos, con huella y fechas.
- El catálogo STAC público respondió, pero no devolvió ninguno de los 24. Su colección FSC existe, pero una consulta directa del 24-12 no devolvió ningún elemento: no faltan solo nuestros productos.
- En el resumen, `MISSING_STAC` reúne «no devuelto» y «error de red»; `catalogue_status` los separa por producto.
- El catálogo STAC beta, que sí los tenía el 19-12, no era accesible desde esta sesión.

**Comparados: 0 de 24.** La coincidencia de huellas sigue UNKNOWN (entre 0 y 100 %). El 19-12 coincidieron identidad y fecha nominal en 24 de 24, pero no se compararon huellas.

## Límites

- Son cotas sobre recibos agregados. No se han releído los ráster originales.
- Dos pasadas de FSC separadas ocho días mezclan nieve que cambia y error de medida. No se pueden separar.
- La elección de sitios y fechas no fue aleatoria: nada de esto se extiende a otras estaciones o temporadas.
- Este trabajo documenta la incertidumbre, pero no la reduce. El corte del 24-12-2026 usa estas cotas para pasar FSC y SCL de bloqueado a parcial; el NDSI sigue bloqueado y ninguna línea queda aprobada.

Para reducirla haría falta:

1. Medidas independientes de nieve (cámaras, balizas o imagen de mayor resolución) en fechas fijadas de antemano.
2. Cifras por banda del proveedor.
3. Acceso al catálogo beta para repetir la comparación.

## Propuesta: la regla `NOT_APPLICABLE` de STAC

**Es una propuesta. No está implementada y necesita la decisión del titular.**

**El problema.** `geo_obs_alpha_gate.py` bloquea toda línea anunciada con algún criterio que no sea `PASS`. En el último recorte, `STAC_METADATA` tiene cuatro en `NOT_APPLICABLE`: soporte nativo, unidades, máscaras y cobertura, e incertidumbre. Tal como está, no puede pasar nunca, aunque se complete todo lo demás.

**Tres de los cuatro sí se pueden evaluar:**

| Criterio | Qué significa para un catálogo | Prueba |
|---|---|---|
| Unidades | Grados WGS 84 y hora UTC | Declarado y comprobado en el recibo |
| Máscaras y cobertura | Productos no devueltos | Ausencias contadas sobre 24 |
| Incertidumbre | Diferencia de huella y fechas entre catálogos | Comparación con tolerancia explícita |
| Soporte nativo | Ninguno: un catálogo no tiene píxeles | No aplicable de verdad |

**Regla propuesta:**

1. Una lista cerrada en el código con una sola excepción: `STAC_METADATA` / `native_support`.
2. Esa excepción exige un motivo escrito en el recorte de evidencia. Sin motivo, error.
3. `NOT_APPLICABLE` en cualquier otra línea o criterio sigue bloqueando.
4. La decisión muestra la excepción aplicada, para que no pase en silencio.
5. Los otros tres criterios se evalúan con su prueba. Ninguno pasa a `PASS` por esta regla.

**Pruebas que debería incluir:** la excepción sin motivo falla; la misma marca en `NDSI` bloquea; una línea con `PARTIAL` sigue bloqueada; los recortes anteriores siguen dando `NO_GO`.

**Alternativa sin tocar la puerta:** dejar de anunciar `STAC_METADATA` como línea propia y tratarla como apoyo de las demás. Es más simple, pero reduce el alcance anunciado.

**Recomendación:** la lista cerrada. Conserva el alcance completo y solo exime lo que no existe. Aun aprobada, la línea seguiría bloqueada por licencias, por la prueba del commit exacto y por la comparación de huellas pendiente.

## Atribución

Generated using European Union's Copernicus Land Monitoring Service information. Contiene datos modificados de Copernicus Sentinel 2025-2026.
