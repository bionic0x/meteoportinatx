# NWP-01/02 · AIFS ENS en sombra y ledger prospectivo del Pirineo

**Fecha:** 30-11-2026. **Estado:** implementado en sombra. **No cambia los pesos operacionales, el JSON publicado
ni los avisos.** Solo actúa en una máquina con un ledger privado (`METEO_LEDGER` fuera del repositorio). En Pages
y Render no hay `METEO_LEDGER`, así que el código en sombra no se ejecuta ni hace peticiones adicionales. Sin
verificación independiente; está prevista a partir del 2-12.

Decisiones del titular aplicadas (30-11): D-M1 (AIFS ENS dentro de la familia ECMWF, en sombra) y D-M3 (ledger
prospectivo en sombra dentro del ciclo). Contexto: [`MODELOS-PIRINEO-PROTOCOLO.md`](MODELOS-PIRINEO-PROTOCOLO.md).

## 1. Qué hace

| Pieza | Archivo | Comportamiento |
|---|---|---|
| AIFS ENS en sombra | `src/pirineo_meta.py` (`SHADOW_ENSEMBLES`, `run(shadow=...)`) | Solo si se pasa `shadow`, descarga `ecmwf_aifs025_ensemble` y lo combina **aparte** como miembro de la familia ECMWF. El resultado devuelto es **idéntico** con o sin sombra, comprobado por prueba. Un fallo de AIFS no cambia `status` ni `sources` |
| Ledger 0–72 h | `src/ledger_pirineo.py` (`record_points`) | Una vez por franja de 6 h congela T y precipitación horarias de AROME HD, ICON-EU e IFS a +6, 12, 24, 36, 48 y 72 h. Solo en puntos con estación horaria de Météo-France a ≤3 km y ≤150 m de desnivel. Registra con el mismo `site_id` las observaciones validadas (Q 0/1) de esa estación para que el ledger las empareje |
| Ledger 15 días | `src/ledger_pirineo.py` (`record_meta`) | Una vez por día UTC congela «nieve ≥ 5 cm en el día» (D+1 a D+10) con la fracción cruda de miembros de cada modelo (IFS ENS, AIFS ENS, GEFS, ICON-EU-EPS), de la mezcla operacional y de la mezcla en sombra. Hoy no hay observación emparejable: queda NO_COMPARABLE, no 0 |
| Enganche | `src/pirineo.py` | Las dos llamadas están dentro de `if METEO_LEDGER`. Su resumen va al registro local (stderr) y **no se publica** |

**Convenciones de ventana:**
- **Temperatura:** valor a la hora t, ventana [t, t+1 h).
- **Precipitación:** acumulado de la hora que termina en t, ventana [t−1 h, t), igual que la RR1 de Météo-France.

**Volumen aproximado:**
- 0–72 h: 3 modelos × 2 variables × 6 plazos por punto emparejado y franja.
- 15 días: 12 puntos × 10 días × 6 series, unos 720 registros al día.

## 2. Separación de resultados

| Clase | Dónde | Uso |
|---|---|---|
| **Operacional** | `extended.json` y `core.json` publicados | No cambia |
| **Prospectivo en sombra** | Ledger privado: congelado antes de su ventana, `PROSPECTIVE` | Verificación futura (protocolo §6) |
| **Observado** | Ledger privado: Météo-France Q 0/1 | Pareja de los anteriores |
| **Retrospectivo** | Fuera de este cambio | Se etiquetará `HINDCAST` y nunca se puntuará como prospectivo |
| **Experimental** | La mezcla en sombra con AIFS | No se publica ni se muestra; sin habilidad verificada |

## 3. Lo que esto no resuelve

- **Añadir AIFS dentro de ECMWF no cambia el reparto por familias.** Del día 6 al 15, GEFS sigue pesando un 50 % en
  la mezcla operacional y también en la de sombra.
- **Tercera familia (D-M2).** Comprobado el 30-11-2026 con una petición a la API de ensembles de Open-Meteo para
  Masella (OBSERVADO):
  - `gem_global_ensemble` (CMC, Canadá): 21 miembros con T, Td, precipitación y nieve hasta unos 16 días;
  - `ukmo_global_ensemble_20km` (MOGREPS-G): 18 miembros hasta unos 10 días.

  CMC es la candidata natural para equilibrar los días 6–15. **No se ha añadido**: requiere una decisión del
  titular, primero en sombra.
- El ledger 0–72 h solo empareja puntos con una estación de Météo-France cercana. XEMA, AEMET, SMA y OBS-NET
  (CYNP, MeteoCadí) quedan para después, siempre con permiso y QC (`OBS-NET.md`).
- **Tw:** el ledger no tiene variable de bulbo húmedo. Añadirla es un cambio de esquema que se propone en el
  protocolo v0.2.
- `provider_run_at` es la hora de descarga, no la del ciclo del modelo (UNKNOWN), igual que en `ledger_shadow`.

## 4. Activación

En la máquina privada del ciclo:

```bash
export METEO_LEDGER="$HOME/meteoportinatx-private/forecast-ledger"   # fuera del repositorio
```

- Si no está definida, no se hace nada.
- Si apunta dentro del repositorio, se rechaza.
- La copia duradera del ledger es responsabilidad del operador. Render Free no sirve
  (`FORECAST-LEDGER-P0.md`).

## 5. Familias ampliadas en sombra (30-11-2026, NWP-03)

Por decisión del titular, la sombra incluye además:
- **CMC/GEPS** (`gem_global_ensemble`) y **MOGREPS-G** (`ukmo_global_ensemble_20km`) como **familias
  independientes**;
- **AIGEFS** (`ncep_aigefs025`) **dentro de NCEP**;
- AIFS ENS sigue dentro de ECMWF.

**La mezcla operacional y sus pesos no cambian**: la prueba compara el JSON completo.

**Prueba real del 30-11-2026** (una ejecución contra Open-Meteo, 12 puntos; OBSERVADO):

| Modelo | Familia | Miembros* | Último dato | Ciclo (meta.json) | Variables |
|---|---|---|---|---|---|
| IFS ENS | ecmwf | 50 | 14-12 23 UTC | 30-11 00 UTC, OK | T, Td, precipitación, nieve |
| AIFS ENS | ecmwf | 50 | 14-12 23 UTC | 30-11 00 UTC, OK | T, Td, precipitación, nieve |
| GEFS (*seamless*) | ncep | 30 | 14-12 23 UTC | UNVERIFIED (producto combinado) | T, Td, precipitación, nieve |
| AIGEFS | ncep | 30 | 14-12 23 UTC | 30-11 00 UTC, OK | **sin Td** (no aporta Tw) |
| ICON-EU-EPS | dwd | 39 | 05-12 06 UTC | **INCOHERENTE**: meta.json dice 06-10 y los datos son actuales | **sin Td** (no aporta Tw) |
| CMC/GEPS | cmc | 20 | 14-12 23 UTC | 30-11 00 UTC, OK | T, Td, precipitación, nieve |
| MOGREPS-G | ukmo | 17 | 10-12 06 UTC | 30-11 00 UTC, OK | T, Td, precipitación, nieve |

\* Miembros perturbados; el control no se cuenta (`_members` solo lee `memberNN`). El último dato llega hasta
el límite de 15 días que pide el motor.

**Reparto uniforme por familia en la sombra** (no son pesos calibrados):

| Días | Familias presentes | Peso de GEFS (familia NCEP) |
|---|---|---|
| 1–5 | 5 | 20 % |
| 6–10 | 4 (sin DWD) | 25 % |
| 11–15 | 3 (sin DWD ni UKMO) | 33 % |

Operacional, sin cambios: 33 % y 50 %.

**Dos hallazgos que afectan también al motor operacional (sin tocarlo aquí):**
1. **ICON-EU-EPS no trae punto de rocío** en Open-Meteo. En la mezcla operacional, la familia DWD no aporta la
   fracción de Tw (queda `None`, no 0). La señal de fase de los días 1–5 descansa solo en ECMWF y NCEP.
2. El **meta.json de ICON-EU-EPS declara un ciclo de octubre** mientras sirve datos actuales. El ciclo se marca
   INCOHERENTE y no se usa. En el ledger, `provider_run_at` toma el ciclo real **solo** cuando meta.json es
   coherente; si no, la hora de descarga.

**Metadatos registrados en el ledger privado:** `pirineo_modelos.jsonl`, una línea por día, con miembros, último
dato, variables, ciclo, estado del ciclo y hora de descarga. La resolución nominal es documental: unos 25 km
para IFS/AIFS 0,25°, GEFS 0,25° y AIGEFS 0,25°; unos 20 km para MOGREPS-G; unos 25 km para GEPS en Open-Meteo
(SUPUESTO, sin verificar en la API).

## 6. Ledger ampliado: bulbo húmedo, presión, procedencia y ventanas de producción de nieve (NWP-04)

**Esquema** (`src/forecast_ledger.py`, aditivo; los registros anteriores siguen siendo válidos):

| Variable nueva | Unidad | Significado |
|---|---|---|
| `wet_bulb_c` | °C | Bulbo húmedo horario |
| `pressure_hpa` | hPa | Presión observada o modelizada (preparada; aún sin fuente en el Pirineo) |
| `tw_run_le_m2_h`, `tw_run_le_m4_h`, `tw_run_le_m6_h` | h | Racha continua más larga con Tw ≤ −2, −4 y −6 °C en la noche de 17 a 09 UTC (18–10 h en invierno, CET) |

- **Campo opcional `provenance`** en pronósticos y observaciones. Dice cómo se obtuvo el valor, por ejemplo
  `tw-psicro.td-modelo.p-estandar-cota` o `tw-psicro.hr-estacion.p-estandar-estacion`.
- **Ciclo real del modelo:** va en `provider_run_at` cuando `meta.json` es coherente (§5); si no, se usa la hora
  de descarga.

**Qué congela `ledger_pirineo`** en los puntos emparejados con una estación de Météo-France:
- **Tw prevista** a los mismos plazos (6–72 h), con la misma función que el motor (`wet_bulb_psychro`, ecuación
  psicrométrica) y la presión estándar a la cota del punto.
- **Ventanas previstas:** para cada noche **completa y futura** dentro de 0–72 h, la racha más larga bajo cada
  umbral, por modelo.
- **Tw observada:** de T y HR validadas (Q 0/1) de Météo-France, con la presión estándar a la cota de la estación,
  porque no hay barómetro en la mayoría.
- **Ventanas observadas:** solo noches con las 16 horas validadas. **Una hora que falta anula la noche**: nunca
  se rellena ni cuenta como 0.

**Límites:**
- La duración N (4 h, sensibilidad a 2, 6 y 8) se aplica al puntuar, no al congelar: se guarda la racha.
- CET fijo: no hay cambio de hora en la temporada de nieve, pero una noche de octubre o de abril con CEST queda
  desplazada una hora.
- Las ventanas por miembro de ensemble (D+1 a D+10) no se congelan todavía: el resumen del ensemble es diario.
  Están en la previsión experimental (trabajo 7).
