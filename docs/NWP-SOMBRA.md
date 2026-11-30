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
