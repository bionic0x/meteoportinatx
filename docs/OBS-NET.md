# OBS-NET v1.0 · Inventario de redes de observación no oficiales: Clima y Nieve Pirineos, MeteoCadí, WeatherLink y WeeWX

**Fecha:** 30-11-2026. **Estado:** inventario de escritorio a partir de páginas públicas. **No se asume ningún
acceso autorizado**: no se ha descargado ninguna serie ni ninguna tabla de estación y no se ha activado ningún
conector. No hay verificación independiente; está prevista a partir del 2-12.

Etiquetas: **OBSERVADO** (leído en la fuente citada el 30-11-2026), **SUPUESTO** (hipótesis de trabajo) y
**UNKNOWN** (no comprobado; no es cero).

Datos: [`datos/obs-net/estaciones_cynp.csv`](datos/obs-net/estaciones_cynp.csv) (44 estaciones) y
[`datos/obs-net/estaciones_meteocadi.csv`](datos/obs-net/estaciones_meteocadi.csv) (12 estaciones).

## 1. Corrección de la premisa: CYNP ya estaba en el motor, pero apagado

Clima y Nieve Pirineos (CYNP) **no** estaba ausente del motor (OBSERVADO en `main`):

- `src/pirineo.py` tiene un conector (`src_cnp`, `parse_cnp_table`) con **4 estaciones de Andorra**: Port
  d'Envalira, Bordes d'Envalira, El Tarter e Incles (`CNP_STATIONS`, `pirineo.py:648`).
- **Está desactivado por diseño** (issue #9, abierta). Sin `permisos/cnp.json` vigente no hace ninguna petición
  (`pirineo.py:1204–1207`), y una prueba lo comprueba (`tests/test_community_permission.py`). Hoy solo existe la
  plantilla `permisos/cnp.example.json`.
- El permiso está documentado en `docs/CNP-PERMISO-20261111.md`. La red **permite difundir sus datos citando la
  fuente**, pero no especifica nada sobre la lectura automatizada: frecuencia, URLs, retención ni revocación.
  **La solicitud al administrador no se ha enviado.**
- Las limitaciones instrumentales ya estaban recogidas en el documento de proyecto «Red ClimayNievePirineos»:
  lluvia infraestimada, calefactor que evapora la llovizna, falsos vuelcos por rocío y viento a 1,5–2 m.

Lo que sí faltaba es lo que pide este trabajo: el **inventario completo de la red**, sus metadatos, su lugar en la
**verificación** (ledger y protocolo multimodelo) y la búsqueda de **duplicados** con otras redes.

## 2. Clima y Nieve Pirineos (CYNP)

| Aspecto | Hallazgo | Estado |
|---|---|---|
| Estaciones | 44 en el directorio: 29 «pirenaicas y prepirenaicas», 14 «no pirenaicas» y Pla de Beret, que solo aparece en los enlaces. El listado completo está en el CSV | OBSERVADO |
| Dominio de MeteoPortinatx | Hasta el 16/12/2026, solo las **4 de Andorra**. Desde el 17/12/2026, con el motor ampliado al Pirineo central, también **11 de Aran y Ribagorza**: Baqueira, Salardú, Llanos del Hospital, Cerler, Benasque, Anciles, Castejón de Sos, Sos, Villanova, Sesué y Laspaúles. Pla de Beret, Tena, Jacetania y Navarra siguen fuera | OBSERVADO |
| Instrumentación | Casi todas son **Davis Vantage Pro 2**, salvo una Vue, dos Pro y una Monitor II. T y HR en pantalla de radiación; la página no dice si está **aspirada** (UNKNOWN). Las pirenaicas tienen el **pluviómetro calefactado** | OBSERVADO |
| Registro y transmisión | Casi todas usan **WeatherLink IP**; algunas, WeatherLink USB | OBSERVADO |
| Frecuencia | Las tablas del sitio se refrescan cada 10 min; WeatherLink.com, cada minuto, con menos datos | OBSERVADO |
| Históricos | El operador dice conservar todo el histórico y publicarlo en el foro. Las páginas por estación muestran gráficos de los meses y años actual y anterior. **No hay descarga estructurada publicada** | OBSERVADO; acceso UNKNOWN |
| WeeWX | La página de la red no menciona WeeWX. Que alguna estación lo use (por ejemplo Larués, según el titular) **no está comprobado** | UNKNOWN |
| Coordenadas | Las fichas y los informes NOAA no las traen: su cabecera va vacía. Sí las publica el **mapa del directorio** (`www.climaynievepirineos.com/estaciones/`), en el marcador `m_<id>` de cada estación, con 6 decimales. Las 11 del Pirineo central usan esas coordenadas (17/12/2026). Las 4 de Andorra siguen con las aproximadas del conector | OBSERVADO |
| Alturas del sensor | El viento está a unos 1,5–2 m salvo excepciones documentadas en fichas por estación, que no se han revisado | Parcial |
| Uso de los datos | Se permite su uso en medios, webs, foros y blogs **citando la fuente**. El autor advierte de acciones legales si se republican repetidamente sin citarla. El pie del sitio prohíbe reproducir la web sin permiso | OBSERVADO |

**Pirineo central (17/12/2026).**
- **Tablas:** las 11 se leyeron una vez con `parse_cnp_table` y todas dan datos frescos. La de Llanos del Hospital está en `llanosdelhospital/tabla_llanos.htm` (`CNP_TABLA`).
- **Pla de Beret:** queda pendiente. No está en el mapa y su tabla da 404.
- **Coste:** el permiso (`permisos/cnp.json`) fija 30 min como mínimo entre consultas, y se respeta. Por ciclo se pasa de 4 a 15 peticiones a CyNP.
- **Inversión observada:** `obs_inversion` y la gráfica de la consola solo usan estaciones del Pirineo oriental (≥1,35° E). Aran y la Ribagorza son otros valles y otra masa de aire, así que no se mezclan.
- **Dominios de SEPI** (`src/pirineo_dominios.py`): el titular activó Aran y Benasque el 17/12/2026. Cumplen las tres condiciones de `can_activate`: decisión registrada, permiso vigente y estaciones con coordenadas del operador. Los resultados de SEPI no se extienden a ellos (`sepi_applicable`).

**Discrepancias con el conector actual** (a revisar antes de cualquier activación, sin consultar las tablas):
- **Bordes d'Envalira:** el mapa del operador la sitúa en 42,5606 N 1,6822 E. El conector usa 42,566 N 1,689 E, unos 0,8 km más allá. Está sin corregir.
- **Port d'Envalira:** el directorio da **2.380 m** y la prueba interna del conector usa 2.408 m.
- **El Tarter:** el slug del directorio es `eltarternordic`; el conector usa `tarter`. Puede ser una URL rota o
  una estación distinta (UNKNOWN).

## 3. MeteoCadí

| Aspecto | Hallazgo | Estado |
|---|---|---|
| Red | **12 estaciones propias** entre Bagà, Gósol, el Pedraforca y Coll de Pal. Alta montaña: Tancalaporta (2.440 m), Pedraforca (2.270 m), Coll de Pal-Puigllançada (2.090 m) y Refugi de Rebost (1.650 m). Valle y Prepirineo: de Gósol (1.450 m) a Bagà Sud (770 m) | OBSERVADO |
| Colaboración | Se presenta como red en colaboración con el Parque Natural del Cadí-Moixeró | OBSERVADO |
| Origen de los datos | Las lecturas llegan **vía Weather Underground cada 15 minutos**. Los ID de WU no se publican | OBSERVADO; ID UNKNOWN |
| Históricos | Archivo diario: máximas, mínimas, rachas, lluvia y humedad, resumen mensual y récords por estación. Coll de Pal tiene datos desde el **1 de mayo de 2024** | OBSERVADO |
| Instrumentación, coordenadas, emplazamiento | No se publican. Solo la altitud y el municipio | UNKNOWN |
| Uso de los datos | Pie «© 2026 Meteocadí» y enlace a un «Avís legal» no revisado. **Ninguna licencia publicada** | UNKNOWN; hasta aclararlo, no reutilizable |

**Interés para nosotros (SUPUESTO):**
- Coll de Pal (2.090 m) es la referencia de la propia red para La Molina, Masella y la Tosa d'Alp.
- Con Tancalaporta (2.440 m) y Rebost (1.650 m), forma un **transecto vertical en la vertiente sur del Moixeró**
  que hoy no cubren XEMA ni AEMET.
- La serie es corta: unos 2,5 inviernos desde 2024.

## 4. WeatherLink, WeeWX y Weather Underground (vías de acceso)

| Vía | Cómo funciona | Qué implica para nosotros |
|---|---|---|
| **WeatherLink v2 API** (Davis) | Solo da acceso a estaciones **propias** o **compartidas con tu cuenta**; una compartición básica tiene que hacerla el propietario. La API usa una clave y un secreto de cuenta, y el secreto debe protegerse | Necesita la **cooperación expresa de cada propietario**, por ejemplo CYNP compartiendo sus estaciones con una cuenta del proyecto. Sería la vía más limpia para series estructuradas. Requiere un secreto que nunca puede ir al repositorio |
| **WeatherLink.com, página pública** | Vista de 1 min con menos campos | Leerla de forma automatizada sería *scraping*: no sin permiso |
| **WeeWX** | Software libre que soporta las Davis Vantage (Pro2 y Vue) por serie, USB o WeatherLink IP | Si un operador lo usa, puede exportar sus archivos (base de datos o informes NOAA) **si quiere compartirlos**. No es una vía de acceso por sí misma |
| **Weather Underground (PWS)** | Plataforma que retransmite MeteoCadí y probablemente otras estaciones | Su API está ligada a cuentas de contribuidores y sus términos limitan la redistribución (UNKNOWN en detalle). **No se usa** sin una revisión de licencias (`support-legal-compliance-checker`) y el consentimiento del operador |

**Conclusión de acceso:** para CYNP, MeteoCadí y cualquier estación Davis privada, la vía es un **acuerdo con el
operador**: WeatherLink compartido, una exportación de WeeWX o un fichero periódico. No vale una lectura no
autorizada de páginas o de API de terceros.

## 5. Duplicados entre redes (candidatos; sin verificar)

| Candidato | Redes | Motivo de sospecha | Cómo resolverlo |
|---|---|---|---|
| Port d'Envalira | CYNP (2.380 m) frente a SMA «Envalira» (Meteociel, 2.510 m) | Mismo topónimo; 130 m de diferencia, así que probablemente son **emplazamientos distintos** | Coordenadas del operador; correlación de series horarias |
| Grau Roig | SMA (estación de invierno), SMA-SAIH y SMA-FEDA | Varios sensores en el mismo paraje | Inventario del SMA |
| Estaciones de MeteoCadí | MeteoCadí y Weather Underground | **Misma estación publicada en dos plataformas** | ID de WU que facilite el operador |
| Estaciones de CYNP | CYNP, WeatherLink.com y posiblemente Meteoclimatic o WU | Retransmisión desde el mismo datalogger | Comparar series: correlación ≈ 1 y desfase constante |
| Cadí (XEMA) frente a Tancalaporta (MeteoCadí) | Oficial y privada | Mismo macizo; Cadí Nord está en la vertiente norte | No son duplicados; sirven de **contraste cruzado** |

**Regla propuesta:** dos registros son la misma estación si están a menos de 100 m en horizontal y 10 m en
vertical, o si la correlación de T horaria supera 0,999 con un desfase constante. En ese caso se conserva **un
solo registro** con la cadena de procedencia: operador → plataformas. Los umbrales son propuestas, no calibradas.

## 6. Calidad y uso en la verificación (protocolo propuesto)

La calidad **no se jerarquiza por ser oficial o privada**: se evalúa estación por estación.

1. **Metadatos mínimos:**
   - coordenadas del operador, altitud y orientación;
   - entorno: suelo, distancia a edificios, cubierta de nieve;
   - pantalla aspirada o pasiva;
   - altura de los sensores;
   - fechas de cambios.

   Sin coordenadas verificadas, la estación no entra en la verificación.
2. **Controles automáticos, por variable:**
   - rango físico;
   - persistencia (valores congelados, como un anemómetro helado);
   - saltos;
   - coherencia T ≥ Td;
   - contraste con vecinos oficiales a la misma cota, separando por hora del día y por régimen (inversión);
   - sesgo de radiación diurna en pantallas pasivas: diferencia de máximas con días de sol y viento flojo.
3. **Variables:**
   - **T y HR:** candidatas a verificación, y son las más fiables según la propia red;
   - **precipitación:** solo cualitativa (llueve o no), por la infraestimación y los falsos vuelcos;
   - **viento:** no se usa contra modelos a 10 m.
4. **Bulbo húmedo observado:**
   - Tw a partir de T, HR y la presión de la estación. Si no hay barómetro, presión estándar por altitud,
     declarada;
   - comparación con la Tw prevista sobre todo entre **las 18:00 y las 10:00** hora local, la ventana de
     producción de nieve;
   - error por franja horaria y por régimen.
5. **Estado en el ledger:**
   - la observación de una red privada entra como `source_type=instrument` con `qc=UNKNOWN` hasta que el
     titular declare un criterio de QC verificado para esa estación. El ledger ya la excluye de la puntuación en
     ese estado;
   - los informes comunitarios (foros) siguen siendo `community` y nunca cuentan como `INSTRUMENT_QC_PASS`.
6. **Separación de resultados:** observaciones oficiales y privadas se puntúan **por separado y juntas**, con
   un análisis de sensibilidad. Una conclusión que solo se sostiene con estaciones privadas se declara así.

## 7. Prioridades y siguientes pasos

| Red | Prioridad propuesta | Aplicación | Bloqueo actual |
|---|---|---|---|
| XEMA (Meteocat) | P0 | Referencia instrumental y Tw observada | Ninguno: datos abiertos ya en el motor |
| Météo-France | P0 | Vertiente francesa; ledger ya activo | Ninguno |
| SMA Andorra | P0 | Andorra y Pas de la Casa | Acceso y archivo UNKNOWN (pendiente de pedir) |
| NIVOSE (Météo-France) | P0 | Alta montaña y nivología | Ninguno para las horarias |
| **CYNP** | **P0** | 4 estaciones en Andorra y microclima de valle y collado | **Permiso** para la lectura automatizada, coordenadas y metadatos |
| **MeteoCadí** | **P0** | Transecto del Moixeró y referencia de La Molina y Masella | **Licencia y permiso**, ID, coordenadas e instrumentación |
| Meteoclimatic | P1 | Densificación (ya en el motor) | Coordenadas de núcleo, no del sensor |
| SAIH Ebro | P1 | Precipitación | Inventario y licencia |
| WeatherLink | P1 | Vía de acceso con acuerdo | Necesita que el propietario comparta |
| Weather Underground | P1 | Vía de acceso | Términos y consentimiento del operador |

**Acciones que solo puede hacer el titular:**
1. Enviar la solicitud a CYNP (borrador en `CNP-PERMISO-20261111.md`) y, si responde, subir `permisos/cnp.json`.
2. Contactar con MeteoCadí por su formulario: permiso, licencia, coordenadas, instrumentación y vía de acceso.
3. Pedir al SMA el acceso y el archivo.

**Acciones técnicas** (otro PR, después de los permisos):
- corregir las discrepancias de altitud y slug del conector;
- ficha de metadatos por estación;
- pruebas de los controles de calidad;
- observaciones al ledger con `qc=UNKNOWN`;
- cálculo de Tw observada.

## 8. No cubierto

- No se ha leído el «Aviso legal» de CYNP ni el «Avís legal» de MeteoCadí.
- Las fichas por estación de CYNP (alturas de sensores) no se han revisado.
- Meteoclimatic, SAIH Ebro y Weather Underground no se han inventariado estación por estación.
- La red del SMA solo se ha visto como listado de estaciones (meteo.ad).
- No se ha evaluado la calidad de ningún dato.

## Fuentes

- Clima y Nieve Pirineos: directorio de estaciones (https://www.climaynievepirineos.com/estaciones/) y «Modo de
  utilización y características» (https://www.climaynievepirineos.com/estaciones/UsoYCaracteristicasCYNP.htm).
- MeteoCadí: https://www.meteocadi.cat/ y ficha de Coll de Pal (https://www.meteocadi.cat/estacions/coll-de-pal).
- WeatherLink v2 API: https://weatherlink.github.io/v2-api y la página de autenticación.
- WeeWX, hardware soportado: https://weewx.com/docs/4.0/hardware.htm.
- SMA, estaciones: https://meteo.ad/en/stations.
