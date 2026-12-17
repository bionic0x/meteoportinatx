# METEOREGIONAL v2.0 · Contraste de la especificación «Scientific & Operational Foundation»

**Fecha:** 16-12-2026 · **Modo:** NEXUS-Sprint, solo lectura · **Decide:** el titular. Este documento no autoriza nada.
Complementa a [`00-contraste-consolidado.md`](00-contraste-consolidado.md), que contrasta la primera auditoría.

## 0. Qué es esto

Llegó un segundo documento externo: una especificación v2.0 que responde a la primera auditoría. Su resumen fiel está en [`espec-v2-resumen.md`](espec-v2-resumen.md). Su autor declara que no inspeccionó ningún repositorio ni ejecutó backtests. Corrige bien varias propuestas de la auditoría 1:

- AIFS no es un modelo de mesoescala;
- la caducidad debe fijarse como cadencia más latencia, no con cifras fijas;
- la fórmula de Stull no sirve en alta montaña;
- no hay un umbral universal de innivación;
- las puntuaciones de 0 a 10 no son métricas.

Muchas de esas correcciones coinciden con lo que el repo ya hace (ver 00, §1).

**Equipo (subagentes de solo lectura):**

| Informe | Perfil | Alcance |
|---|---|---|
| [E](E-licencias.md) | `support-legal-compliance-checker` | Licencias de las fuentes marinas y meteorológicas publicadas |
| [F](F-espec-v2-mapa.md) | `engineering-software-architect` | Contrato de datos, ejes, tipo de probabilidad, procedencia y pruebas R01–R21 frente al repo (136 tests OK, sin red) |
| [G](G-hechos-externos.md) | `testing-reality-checker` | Afirmaciones factuales F1–F12, contrastadas en la web |

## 1. Conclusión

1. **Lo más urgente que destapa la v2.0 no es científico, sino de licencia (P0).** Ver la §2.
2. **Hay tres aportaciones nuevas de verdad** respecto a la auditoría 1 y al repo:
   - **severidad condicional** separada de la probabilidad;
   - **rama de viento convectivo** independiente de la lluvia;
   - **tipo de probabilidad** como campo explícito.

   Ver la §3.
3. **El episodio de agosto de 2026 ya tiene evidencia externa oficial**, lo que corrige el 00, §3:
   - AEMET registra en el aeropuerto de Ibiza una racha de **91 km/h del oeste el día 21**, récord diario de una serie desde 1965. Ese mismo día, Porreres alcanzó 99 km/h y el aeropuerto de Menorca, 121 km/h. Fuente: avance climatológico de Baleares de agosto de 2026, en aemet.es; lo he leído en el PDF descargado.
   - El episodio fue la **noche del 20 al 21**, no solo el 20.
   - Esto respalda una rama de viento convectivo, pero no mide nada en Portinatx ni prueba un reventón.
   - El aviso previo del Govern que cita la v2.0 queda **NO VERIFICADO**.
4. **Hay que rechazar** las etiquetas epistémicas de la v2.0 tal cual: no incluyen UNKNOWN, y adoptarlas sería un retroceso frente a `CLAUDE.md` §6 (F).

## 2. Licencias: hallazgo P0 (lo decide el titular)

He abierto yo cada cita de esta sección.

| ID | Sev. | Hallazgo | Evidencia |
|---|---|---|---|
| L-01 | **P0** | Las series crudas de las boyas de PORTUS (Hs, Hmax, Tp, dirección, temperatura del agua, corriente) y del mareógrafo de Ibiza se copian a `mar.json`, que es público en Pages y en la API de Render. | `src/portinatx_degen.py:4736-4740`; `scripts/build_site.py`; `src/nowcast_backend.py` (E) |
| L-02 | **P0** | Se leen de la API interna del portal con cabeceras que imitan a un navegador y al propio sitio (`User-Agent: Mozilla/5.0`, `Origin` y `Referer` de portus.puertos.es), no como un cliente identificado. | `src/portinatx_degen.py:1215-1218` |
| L-03 | P0 | El repo no documenta ninguna licencia de PORTUS: solo «sin clave». PORTUS no pasa por la compuerta `permisos/`. | `src/portinatx_degen.py:4924`; `docs/agency/06-FUENTES-Y-LICENCIAS.md` (no figura) |
| L-04 | P1 | El ledger guarda valores de PORTUS y el titular aceptó el 15-12-2026 publicar los `.jsonl` en el repo público, dejando abierta la cuestión de la licencia. | `docs/FORECAST-LEDGER-P0.md:136`; `src/ledger_shadow.py:83` |
| L-05 | P1 | SOCIB (radar HF) y EMODnet salen sin atribución visible. El repo se contradice sobre si se pueden redistribuir los datos de XEMA de Meteocat. | `src/pirineo.py:847` frente a `src/knowledge_base.py:161` (E) |

**Condiciones de PORTUS encontradas fuera.** El manual de Descargaportus de Puertos del Estado (2021) limita el uso al propósito de la petición, exige citar la fuente y prohíbe transferir los datos a terceros. El agente lo vio en un extracto de búsqueda, sin abrir el documento. Si esas condiciones valen también para la API en tiempo real es **SUPUESTO**.

**Opciones para el titular** (no he aplicado ninguna):
1. Sacar las series crudas de PORTUS de las salidas públicas y publicar solo derivados con atribución y enlace.
2. Pedir autorización por escrito a Puertos del Estado y preguntar si hay una vía de acceso oficial.
3. Identificar el cliente con honestidad en las cabeceras.
4. Dar de alta PORTUS, SOCIB y EMODnet en el catálogo de fuentes con su licencia, y añadir atribución visible. Pirineo ya tiene un mecanismo `atribuciones` reutilizable (`src/pirineo.py:1357-1406`).

## 3. Lo que aporta la v2.0 frente al repo

| ID | Sev. | Hallazgo | Evidencia | Recomendación | Esf. |
|---|---|---|---|---|---|
| V2-01 | P1 | **Probabilidad y severidad van mezcladas** en un único nivel (`quiet`, `watch`, `alert`, `alarm`). La severidad condicional solo aparece en el prompt del chat; el motor no la calcula. | `src/portinatx_degen.py:352`, `:2043-2060` (F) | Diseñar el eje de severidad condicional sin tocar todavía los umbrales | M |
| V2-05 | P1 | **El frente de racha no entra en el eje de peligro local.** `gustfront` está entre los canales observados y en la precaución, pero no en el diccionario de `local_hazard_state`. | `src/portinatx_degen.py:3033` frente a `:3050-3051` (lo he comprobado) | Incluirlo en el eje y añadir el test R09. Es la rama de viento convectivo que pide el episodio del 21-8. | S |
| V2-06 | P2 | La desescalada desde alerta solo acepta un pluviómetro como evidencia. En un episodio de solo viento, la bajada queda retenida. **El fallo es conservador:** mantiene el nivel, nunca lo baja de más. | `src/portinatx_degen.py:2698-2705` (lo he comprobado) | Evidencia de bajada por familia de peligro | M |
| V2-04 | P1 | Con 0 de N miembros, la consola muestra «0 %» sin denominador. La vecindad solo implementa «en algún punto del radio», no «punto suavizado», y no lo dice. | (F) | Mostrar «0/N» y la definición del evento; tests R06 y R07 | S |
| V2-03 | P2 | El tipo de probabilidad se indica en prosa, con tres redacciones distintas y sin un campo propio. | (F) | Añadir el campo `probability_type` al contrato | S |
| V2-02 | P2 | `Channel.confidence` es una etiqueta fija por tipo de canal, no una confianza medida. | (F) | Renombrarla o documentarla | S |
| — | P2 | **Contrato de datos:** el ledger cubre 11 de los 17 campos de forma total o parcial. Faltan la versión del modelo del proveedor, la coordenada vertical, la agregación y los flags de calidad estructurados. La procedencia tiene un solo nivel: no guarda el modelo de contorno ni las condiciones iniciales. | `src/forecast_ledger.py` (F) | Ampliar el esquema común del paquete 01 (00, §4, paso 3) | M |

**Pruebas R01–R21 de la v2.0** (F):

| Estado | N.º | Pruebas |
|---|---|---|
| Existen | 8 | R01 (en el motor), R05, R14, R16, R17, R18, R19, R20 |
| Parciales | 6 | R02, R03, R07, R13, R15, R21 |
| Se cumplen por construcción, sin test | 2 | R08, R10 |
| Ausentes | 4 | R04, R06, R09, R11 |
| No aplica hoy | 1 | R12 |

**Estado a 17-12-2026 (PR #206):** V2-05, V2-04 y H-03 están implementados, con las pruebas de `tests/test_meteoregional_v2.py` y las ampliaciones del test de navegador `tests/test_avisos_portinatx_browser.py`.

- **V2-05:** el `frente_racha` entra en el eje de peligro local, en la vista pública y en las tarjetas de barco y de meteorólogo. Su nivel mide el **cambio brusco** (salto de temperatura, presión y viento), no la fuerza del viento: «sin señal destacada» no significa «sin viento».
- **V2-04:** las fracciones del ensemble llevan denominador («0/31, ningún miembro; no es imposible») y la vecindad indica su radio y que no es probabilidad en el punto.
- **H-03:** la ficha del aprendizaje dice `n_eff/(n_eff+5)`, como el código. No se ha cambiado el código.
- **V2-06: retirado, bloqueado por un prerrequisito.** Se implementó y la revisión independiente encontró una regresión de seguridad confirmada. En un episodio de solo viento, con radar y pluviómetros sin dato, la bajada desde alerta pasaba cuando antes se vetaba: la falta de dato de lluvia acababa tratada como calma. Además, la única evidencia de «viento compatible» era el detector de frente de racha, que da 0 con viento fuerte sostenido. Mientras PORTUS esté suspendido no hay ningún canal que mida la magnitud del viento, así que no existe evidencia segura que sustituya al pluviómetro. Se mantiene la regla del pluviómetro y queda una regresión que lo fija. **Prerrequisito para reabrirlo:** un canal de racha medida (AEMET, METAR o una estación con permiso), con frescura y umbral propios.

H-01, H-02, H-04 y H-05 se cerraron en #200.

## 4. Hechos externos (G)

| Afirmación de la v2.0 | Veredicto |
|---|---|
| 91 km/h en el aeropuerto de Ibiza | **CONFIRMADO**, pero el **día 21**, no el 20 (AEMET, avance de Baleares de agosto de 2026) |
| Aviso del Govern (turbonada, 70–90 y unos 100 km/h) | NO VERIFICADO |
| DANA Adam | **CONFIRMADO** (AEMET, resumen de octubre de 2026). En Baleares fueron los días **18, 19 y 20**. El repo la fecha del 17 al 20, que es correcto. |
| Contradicción interna de AEMET sobre el aeropuerto de Ibiza el 18-10 | 124 l/m² en el avance balear frente a 176,9 mm en el resumen nacional: anotarlo antes de usar cualquiera de las dos cifras en forense |
| DANA Alice, 70,2 mm en Sant Joan de Labritja | Confirmado de forma indirecta. La fecha del nombramiento queda NO VERIFICADA. |
| AIFS v2 e IFS 50r1 el 12-may-2026, inicializado con el control IFS | Confirmado solo por fragmentos del buscador. La cifra «~31 km» no consta literalmente en la fuente. |
| Radar de La Panadella fuera de servicio desde el 14-9-2026, unos 5 meses | **CONFIRMADO** en meteo.cat. El repo no usa ese radar. |
| F5, F6, F8–F12 | NO VERIFICADOS: la red de la sesión no permitía abrir esas fuentes |

## 5. Plan actualizado (lo decide el titular)

Este plan sustituye al del 00, §4, en el orden de prioridad:

| Orden | Trabajo | Quién |
|---|---|---|
| 0a | **Decidir sobre PORTUS** (L-01 a L-04): retirar las series crudas, pedir permiso o ambas cosas | **Titular** |
| 0b | Consolidar la captura prospectiva, el almacén durable y `archive.yml` (00, §4) | **Titular** |
| 1 | PR aparte para que los datos ausentes no parezcan calma ni frescura: H-01, H-04 y H-05, con tests | Ingeniería |
| 2 | PR aparte para la rama de viento convectivo: V2-05, el test R09 y la reconstrucción forense del 20-21/8/2026 con observaciones oficiales | Ingeniería y forense |
| 3 | PR aparte para el superensemble y el denominador: H-02, H-03, V2-04, con R02, R03 y R06 | Ingeniería |
| 4 | Diseñar la severidad condicional (V2-01) y ampliar el contrato de datos | Arquitectura, con decisión del titular |

## 6. Límites

- Se trabajó sobre un **resumen** de la v2.0, no sobre su texto original.
- **Licencias:** es una revisión de cumplimiento, no un dictamen legal. Las condiciones de PORTUS se vieron en un extracto de búsqueda.
- **Red:** solo se pudieron abrir aemet.es y meteo.cat. ECMWF, CAIB y la prensa se leyeron solo en fragmentos del buscador.
- **Verificación:** he comprobado yo los puntos que sostienen las conclusiones: L-01, L-02, L-03, L-04, V2-05, V2-06 y el récord de 91 km/h del día 21. El resto descansa en los anexos E, F y G.
- **Independencia:** los informes salen de la misma sesión y del mismo modelo. Separar roles no equivale a juzgar de forma independiente.
