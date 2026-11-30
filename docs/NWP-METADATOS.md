# NWP-06: metadatos de ciclo y calidad de los modelos

**Estado (30-11-2026):** implementado en la sombra (`pirineo_meta.model_metadata`). No cambia ni los pesos
operacionales ni lo publicado.

## 1. Cuatro tiempos distintos

| Campo | Qué es | De dónde sale | ¿Es el ciclo? |
|---|---|---|---|
| `ciclo_utc` + `ciclo_estado` | Inicialización declarada por el proveedor | `last_run_initialisation_time` de meta.json | Solo si el estado es `OK` |
| `publicacion_utc` | Cuándo el proveedor sirvió esa emisión | `last_run_availability_time` (solo si el ciclo es `OK`) | No |
| `descargado_utc` | Nuestra descarga | Reloj del sistema | **Nunca** |
| `horizonte_ultimo_utc` / horas válidas | Validez de cada valor | Eje temporal de la respuesta | No |
| `ciclo_inferido_utc` | Inferencia cuando meta.json no sirve | Última hora con datos − alcance nominal | No: no cambia el estado ni alimenta `provider_run_at` |

Estados: `OK` (declarado y coherente), `UNVERIFIED` (sin meta.json o ilegible) e `INCOHERENTE` (declarado más
de 2 días antes que los datos). El ledger solo usa `provider_run_at` con `OK`, igual que antes.

## 2. Comprobación de meta.json (30-11-2026, ~14:00 UTC)

| Nombre en meta.json | Inicialización | Disponible | Paso |
|---|---|---|---|
| `ecmwf_ifs025_ensemble` | 30-11 00Z | 10:51Z | 3 h |
| `ecmwf_aifs025_ensemble` | 30-11 00Z | 08:22Z | 6 h |
| `ncep_gefs025` | 30-11 06Z | 11:47Z | 3 h |
| `ncep_gefs05` | 30-11 06Z | 12:42Z | 3 h |
| `ncep_aigefs025` | 30-11 00Z | 10:57Z | 6 h |
| `cmc_gem_geps` | 30-11 00Z | 08:09Z | 3 h |
| `ukmo_global_ensemble_20km` | 30-11 00Z | 09:27Z | 1 h |
| **`dwd_icon_eu_eps`** | **06-10 00Z** | 06-10 03:11Z | 1 h |
| `dwd_icon_eps`, `dwd_icon_d2_eps` | 06-10 | 06-10 | 1 h |
| `ncep_gefs_seamless`, `icon_eu_eps` | sin meta.json | — | — |

## 3. Incoherencias resueltas

1. **GEFS seamless:** no tiene meta.json propio. Ahora se lee el de `ncep_gefs025` (GEFS 0,25°, que cubre los
   10 primeros días del «seamless»). Su ciclo coincide con el de `ncep_gefs05`. Pasa de `UNVERIFIED` a `OK`.
2. **ICON-EU-EPS:** el meta.json de Open-Meteo para **todos** los ensembles de DWD está congelado en el
   06-10-2026. Sin embargo, los datos son del día:
   - la serie de la captura de prueba (NWP-05) termina el 05-12 a las 06Z, justo 120 h después del ciclo del
     30-11 a las 06Z;
   - el servidor de datos abiertos de DWD tiene el ciclo 2026113000.
   
   Por eso el estado sigue siendo `INCOHERENTE`: no se da por verificado. Se añade `ciclo_inferido_utc` (06Z en
   el ejemplo) solo si se cumplen tres condiciones:
   - la serie termina **antes** del eje pedido;
   - la inferencia cae en 00/06/12/18 UTC;
   - no es anterior al inicio de los datos menos 1 día ni posterior a la descarga.
3. **Primera hora válida ≠ ciclo:** Open-Meteo devuelve el eje desde las 00Z del día pedido, sea cual sea el
   ciclo. La clave de la captura (NWP-05) usa el ciclo verificado o, si no lo hay, el contenido. Nunca usa la
   primera hora.

**Acción para el titular (opcional):** comunicar a Open-Meteo que los meta.json de DWD llevan congelados desde
el 06-10-2026. No se ha hecho.

## 4. Humedad (Td o HR) en ICON-EU-EPS y AIGEFS

| Modelo | En Open-Meteo | Alternativa investigada | Estado |
|---|---|---|---|
| ICON-EU-EPS | Sin Td ni HR (respuesta real del 30-11) | Datos abiertos de DWD (`opendata.dwd.de/weather/nwp/icon-eu-eps/grib/`). Hay `t_2m`, `ps` y `qv` en los niveles de modelo 72–74, los más bajos, pero **no** `td_2m` ni `relhum_2m`. Se podría derivar Td cerca de la superficie con `qv` del nivel 74 y `ps`: e = q·p/(0,622 + 0,378·q) | **OBSERVADO** el listado. Derivación **sin implementar**: necesita GRIB2 en rejilla icosaédrica (eccodes), descompresión bz2 e interpolación con `clat/clon`. Esfuerzo M. Además, el nivel 74 no está a 2 m, así que habría que validar el sesgo antes de usarlo para Tw |
| AIGEFS | Sin Td ni HR | NOMADS `aigefs.tXXz.sfc.fNNN.grib2`: solo U/V a 10 m, T a 2 m, PRMSL y APCP. Ninguna humedad en superficie | **OBSERVADO** (inventario NCO). La humedad en niveles de presión es **UNKNOWN**: no se ha encontrado su inventario. Aunque existiera a 850 hPa, no equivale a la humedad a 2 m en montaña |

**Conclusión:** AIGEFS sigue sin Tw (declarado como ausente, nunca 0). Para ICON-EU-EPS hay una vía técnica
(DWD qv + ps), pero exige una tubería GRIB y una validación del sesgo frente a Td a 2 m. Queda propuesta como
trabajo aparte; no se mezcla con la captura.

## 5. Lo que no cambia

- Los pesos operacionales (33/50 %) y el JSON publicado: `run()` sin sombra no llama a `model_metadata`. Una
  prueba lo comprueba byte a byte.
- Un ciclo inferido no es un ciclo verificado. Una hora de descarga tampoco.
