# GEO-07 · Fase 07-0 — Inventario de datos para verificar la interacción frente/tormenta–relieve

**Estado:** borrador, 28-11-2026. Depende del protocolo `docs/GEO-07-PROTOCOLO.md` v0.1 (fusionado en #82; sigue en borrador, no congelado).
**Alcance:** qué observaciones existen para verificar los submódulos 07a–h, con qué profundidad de archivo,
licencia y coste. No descarga nada, no activa proveedores y no toca el motor operativo.
**Sin verificación independiente:** los agentes revisores (Ante/NEXUS) no están disponibles hasta el 2-12-2026.

Etiquetas: **OBSERVADO** = comprobado en el código del repositorio o en la documentación oficial consultada hoy;
**SUPUESTO** = deducido, sin comprobar de forma directa; **UNKNOWN** = sin información suficiente.

## 1. Conclusión

1. **Hay datos suficientes para verificar el föhn (07e) y el bloqueo y desvío del flujo (07b/07c) con estaciones.**
   El motor ya lee las estaciones XEMA y las de Météo-France, y los pares barlovento/sotavento ya están definidos.
2. **No hay archivo de radar en reflectividad.** El radar de Météo-France y RainViewer solo sirven en tiempo
   real. Para un archivo de precipitación en Francia, la vía es **Coméphore** (reanálisis radar + pluviómetros,
   horario, ~1 km). En el lado español y en Andorra, el archivo de radar es UNKNOWN.
3. **Rayos: archivo continuo de MTG-LI solo desde julio de 2024.** Eso limita la verificación convectiva (07f/07g)
   a unas dos temporadas cálidas. El repositorio ya tiene el conector (`EUMETSAT_KEY`/`EUMETSAT_SECRET`), pero
   solo para tiempo real.
4. **El archivo del propio motor es el cuello de botella para R1** (la referencia «diagnóstico actual»). Sin un
   almacenamiento persistente de las salidas (decisión pendiente del usuario), R1 solo puede reconstruirse para
   episodios con perfiles de modelo recuperables.

## 2. Inventario

| ID | Fuente | Variables | Cobertura | Archivo | Acceso, clave y licencia | Estado | Uso en GEO-07 |
|---|---|---|---|---|---|---|---|
| D1 | **XEMA (Meteocat)**, Socrata `nzvn-apee` | T, HR, viento, racha, p, precipitación (semihorario) | Cataluña: Cerdanya, Alt Urgell, Ripollès | Plurianual en el portal abierto (profundidad por estación UNKNOWN) | Sin clave; datos abiertos de la Generalitat (licencia a confirmar por estación) | OBSERVADO: conector en `src/pirineo.py` | Föhn del sur y del norte en el lado catalán; frentes de racha (07f) |
| D2 | **Météo-France HOR**, `src/mf_obs.py` (`H_{dept}_latest`) | T, HR, viento, p, precipitación horaria | Ariège (09) y Pyrénées-Orientales (66): Porté, Font-Romeu, Les Angles… | Los ficheros `latest` cubren el año en curso y el anterior; los históricos completos, en ficheros por década del mismo servicio (SUPUESTO por la convención de nombres) | Licence Ouverte 2.0 (Etalab) | OBSERVADO: conector; histórico SUPUESTO | Pares de föhn `porte→puigcerda` y `les_angles→font_romeu` |
| D3 | **Estaciones de Andorra** (SMA / Andorra Recerca + Innovació) | T, HR, viento | Pas de la Casa, Encamp… | UNKNOWN | UNKNOWN: sin acuerdo de acceso documentado en el repositorio | UNKNOWN | Par `pas_casa→encamp` (FOEHN_PAIRS); sin datos, el par queda UNKNOWN |
| D4 | **Radar Météo-France** (API pública) | Reflectividad, lámina | Francia | **Sin archivo: retención de ~20 h** | Clave gratuita de portail-api | OBSERVADO (documentación oficial) | Solo nowcast; no sirve para verificar episodios pasados |
| D5 | **Coméphore** (Météo-France) | Lámina horaria radar+pluviómetros, ~1 km | Francia metropolitana, márgenes incluidos | Plurianual (año de inicio y fecha de corte UNKNOWN hasta abrir la ficha completa) | data.gouv.fr, Licence Ouverte 2.0 | OBSERVADO: ficha publicada; contenido no descargado | **Referencia de precipitación** para el realce orográfico (07d) en la vertiente norte y en la Cerdagne |
| D6 | **Radar AEMET / Meteocat** | Reflectividad compuesta | España | UNKNOWN para archivo descargable sin petición formal | UNKNOWN | UNKNOWN | Sin él, el realce y la sombra en la vertiente sur se verifican solo con pluviómetros (D1) |
| D7 | **RainViewer** (teselas) | Reflectividad renderizada (no dBZ) | Global | Solo las últimas horas | Gratuito; condiciones de uso propias | OBSERVADO: `portinatx_degen.py`, `src/radar_motion.py` | Solo seguimiento de ecos en tiempo real (07g); no cuantitativo |
| D8 | **MTG-LI** (EUMETSAT) | Grupos y flashes de rayo | Disco completo | **Continuo desde jul-2024** | EUMETSAT Data Store, clave gratuita; licencia EUMETSAT | OBSERVADO: conector `src_lightning`; archivo según el Data Store | Verificación convectiva (07f/07g) en 2024–2026 |
| D9 | **Perfiles de modelo** (Open-Meteo: ECMWF, ICON, AROME) | T, HR, u, v por niveles de presión | Malla del modelo | El archivo de pronósticos históricos depende del modelo; profundidad UNKNOWN | Open-Meteo sin clave (uso no comercial) | OBSERVADO: perfiles en `src/pirineo.py`; archivo UNKNOWN | Entradas de Fr, N y U⊥ (07a–c); referencia R2 |
| D10 | **ERA5 / CERRA** (Copernicus CDS) | Perfiles de reanálisis | ERA5 a 0,25°, CERRA a 5,5 km | 1940– / 1984– | Clave CDS (pendiente del usuario); licencia Copernicus | SUPUESTO hasta tener la clave | Reconstrucción de N y Fr en episodios antiguos |
| D11 | **Archivo del motor** (salidas JSON) | Diagnósticos de föhn, orografía, cota | Puntos del motor | **Sin almacenamiento persistente** | Propio | OBSERVADO: no hay histórico en el repositorio | Referencia R1; requiere decidir el almacenamiento |
| D12 | **DEM GLO-30 y derivados GEO-01** | Altitud, barrera, exposición | Pirineo oriental | Estático | Copernicus DEM, licencia gratuita con atribución | OBSERVADO (`docs/datos/sepi-geo01/`) | h_eff (barrera) y orientación de cada transecto |

## 3. Huecos que bloquean fases

| Hueco | Bloquea | Opciones (decide el usuario) |
|---|---|---|
| Sin estaciones de Andorra (D3) | Par `pas_casa→encamp` | Pedir acceso a SMA/AR+I, o declarar el par UNKNOWN de forma permanente |
| Sin radar descargable en la vertiente sur (D6) | Realce y sombra pluviométrica al sur (07d) | Pluviómetros XEMA; solicitar archivo a Meteocat |
| Archivo de rayos corto (D8) | Estadística convectiva (07f/07g) | Aceptar n pequeño y declararlo; no extrapolar |
| Sin archivo del motor (D11) | Referencia R1 | Almacenamiento persistente (pendiente desde F05) |
| Sin clave CDS (D10) | Episodios anteriores a los perfiles disponibles | El usuario define la clave en el entorno, nunca en el repositorio |

## 4. Próximo paso propuesto (07-2)

Seleccionar episodios según el §6 del protocolo **antes** de mirar las salidas del núcleo. Empezar por el föhn
del norte en `porte→puigcerda` (D2 + D1, ambos con conector) y el realce en la vertiente norte con Coméphore (D5).
Fijar la lista y registrarla en el §13 antes de ejecutar.

## 5. Actualización del 29-11-2026: fuentes P1 (Coméphore, MTG-LI y perfiles históricos)

Verificado en la documentación oficial; **no se ha descargado ningún archivo masivo**.

| ID | Fuente | Hallazgo | Estado | Consecuencia para GEO-07 |
|---|---|---|---|---|
| D5 | **Coméphore** | Reanálisis horario de precipitación por fusión de radar y pluviómetros, ~1 km, Francia metropolitana. **Empieza el 01-01-1997** y se amplía cada mes con el mes N−2. Ficheros mensuales tar de unos 200–250 MB (≈ 29 GB para 2015–2025). En el foro de data.gouv consta un **cambio de coordenadas desde agosto de 2024**. | OBSERVADO (ficha de data.gouv); cobertura en la vertiente española **UNKNOWN** (producto francés) | Sirve como referencia de lámina para 07c en la vertiente francesa y la Cerdagne. Requiere un recorte en origen y tratar la discontinuidad de agosto de 2024 |
| D8 | **MTG-LI** | Difusión preoperativa desde **julio de 2024** y operativa desde el **31-10-2024**. Productos de nivel 2: grupos (LGR), flashes (LFL) y acumulados (AF, AFA, AFR), en el EUMETSAT Data Store con credenciales. El repositorio ya tiene el conector (`EUMETSAT_KEY` / `EUMETSAT_SECRET`) | OBSERVADO (publicaciones de EUMETSAT); profundidad del archivo descargable **por comprobar con la credencial** | 07f queda en 2 temporadas convectivas (2025 y 2026). Hay que declarar el cambio de preoperativo a operativo dentro de 2024 |
| D9 | **Perfiles por niveles de presión** (Open-Meteo) | Según su documentación, el *Historical Forecast API* (y el *Single Runs API*, con ejecuciones tal como se emitieron) archiva niveles de presión **desde 2021 o 2022 según el modelo**. El reanálisis (*Historical Weather API*, desde 1940) se documenta sin niveles de presión: **no comprobado**. La prueba directa de hoy falló por **cupo diario agotado** desde este entorno | 2021/22–: SUPUESTO (documentación); antes: **UNKNOWN** | **Fr, N y U⊥ con perfiles de modelo solo desde 2021–2022.** Para 2015–2020 hace falta ERA5 o CERRA (CDS). El periodo 2015–2025 del §12 del protocolo depende de la clave CDS |
| D10 | **ERA5 / CERRA** | Sin cambios: requiere clave CDS (pendiente del titular) | SUPUESTO | Necesario para la clasificación sinóptica principal y para los perfiles anteriores a 2021 |

**Consecuencia para el protocolo (para la v0.3/v0.4, no aplicada aquí):**
- Sin la clave CDS, los submódulos que necesitan perfiles verticales (07b bloqueo; Fr en 07c y 07e) **solo cuentan con 2021–2025**.
- Los que se verifican solo con estaciones (contraste de precipitación en 07c, proxy de föhn 07e-P y canalización 07d) **sí cuentan con 2015–2025**, según la auditoría 07-2a.
- Propuesta: declarar dos periodos en el §6: «estaciones» 2015–2025 y «perfiles» 2021–2025, o 2015–2025 con CDS.

**Pendiente:**
- probar el *Historical Forecast API* cuando haya cupo, y cuantificar la cobertura real de Coméphore en la Cerdanya;
- comprobar con la credencial ya configurada la profundidad del archivo LI del Data Store;
- licencia de Coméphore: según la ficha, Licence Ouverte de Météo-France, **por confirmar en el fichero**.

## 6. Actualización del 30-11-2026: periodos y preparación del CDS

- **Periodos adoptados** (protocolo §6.3): estaciones 2015–2025; perfiles 2021–2025 donde haya cobertura medida;
  2015–2025 completo con ERA5/CERRA cuando exista la clave CDS.
- **D9, prueba parcial** (Historical Forecast API de Open-Meteo, punto 42,43 N 1,93 E, el 30-11-2026; varias
  respuestas rechazadas por el cupo diario):

  | Modelo | Fecha | Horas con T a 850 hPa | Estado |
  |---|---|---|---|
  | `gfs_seamless` | 23-03-2021 | 24/24 | OBSERVADO |
  | `gfs_seamless` | 01-06-2020 | 0/24 | OBSERVADO |
  | `ecmwf_ifs025` | 23-03-2021 y 01-06-2022 | 0/24 | OBSERVADO |
  | `icon_seamless` | 01-06-2020, 23-03-2021 y 15-01-2022 | 0/24 | OBSERVADO |
  | `meteofrance_seamless` | 01-06-2020, 23-03-2021 y 15-01-2022 | 0/24 | OBSERVADO |
  | Resto de combinaciones | — | — | UNKNOWN (cupo) |

  Conclusión provisional: en 2021–2022 los perfiles históricos de este API pueden depender solo de GFS. Hay que
  medir el inicio de cada modelo antes de congelar.
- **D10, CDS:** `scripts/geo07_cds.py plan` genera 396 peticiones mensuales para 2015–2025:
  - ERA5 en niveles de presión: T, HR, q, u, v, w y geopotencial a 925–500 hPa;
  - ERA5 en superficie: CAPE, presión, T y Td a 2 m, viento a 10 m e IVT;
  - CERRA en niveles de presión, solo como contraste.

  `run` solo descarga con `cdsapi`, credenciales del titular fuera del repositorio y licencias aceptadas, y
  siempre a un destino fuera del repositorio. Nada se ha descargado.
