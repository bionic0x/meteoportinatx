# NWP-EVO · Evolución de las predicciones entre pasadas

**Fecha:** 15-12-2026. **Estado:** implementado y probado **solo con capturas sintéticas** en el formato real de
NWP-05. **No hay datos reales que analizar todavía:** la captura prospectiva (B2 en `ROADMAP.md`) está pendiente de
activación y lleva 0 capturas acumuladas. Nada de esto entra en el motor, en la web, en los pesos ni en los avisos.

> Diagnóstico experimental. No es un aviso oficial ni sustituye a AEMET, Meteocat, SMA ni Météo-France.
> Un dato ausente es UNKNOWN, no cero.

## 1. Pregunta que responde

Para un mismo instante válido, ¿cómo ha cambiado la previsión de una pasada a otra del modelo?

Los predictores lo llaman *dprog/dt*. Sirve para distinguir tres situaciones:
- una previsión que se asienta;
- una que **deriva** en un sentido (más fría, más húmeda, isocero más bajo);
- una que **oscila** de pasada en pasada.

También mide si el conjunto se estrecha o se abre a medida que se acerca el instante, y si los modelos cambian en
el mismo sentido.

## 2. Dimensiones

| Dimensión | Qué cubre |
|---|---|
| Pasada × plazo | Ciclo verificado por NWP-06. Plazo = inicio de la ventana − ciclo. Se excluyen las ventanas que empiezan antes del ciclo, porque no son previsión pura |
| Nivel | Superficie y 1000–500 hPa (pista `perfiles`). Un nivel cuya altura geopotencial queda bajo la superficie del modelo está extrapolado y se descarta. Un nivel sin altura geopotencial con la que comprobarlo es UNKNOWN; no se da por bueno |
| Variable | T, Td, HR, Tw (derivada en la captura), presión a nivel del mar, altura geopotencial, racha, viento, precipitación y nieve. Si el proveedor declara una unidad distinta de la esperada, la variable se descarta (UNKNOWN) |
| Derivados de columna | **Isocero**: primer paso de T > 0 a T ≤ 0 subiendo desde T a 2 m sobre la superficie del modelo, interpolado en altura geopotencial. Una columna helada es un valor censurado y no entra en medias ni derivas. Sin paso hasta 500 hPa, UNKNOWN. **Columna helada** y **capa cálida en altura** (T > 0 sobre una capa ≤ 0, riesgo de lluvia engelante): fracción de miembros. **Gradiente 850–500 hPa** en °C/km (estabilidad) |
| Vector | Viento como (u, v) en m/s. Media vectorial del conjunto. Dispersión = distancia cuadrática media al vector medio. Revisión = módulo del vector diferencia, con el giro de dirección si ambos superan 1 m/s |
| Miembro | Media, desviación típica muestral (n − 1, también en el viento), p10 y p90 del conjunto. Un determinista tiene dispersión UNKNOWN, no 0 |
| Modelo | Con la última pasada de cada modelo: dispersión entre modelos y acuerdo en el sentido del cambio. Declara el ciclo y el plazo de cada modelo, y si los ciclos son distintos |
| Punto | Los de la captura: 6 estaciones con base y cima; un punto por estación en `perfiles` |

**Ventanas temporales:**
- variables instantáneas: cada `--paso-h` horas (6 por defecto);
- precipitación y nieve: suma por día UTC con la convención de NWP-SOMBRA. La hora t cierra el intervalo
  [t−1 h, t), así que el día D va de D 01:00 a D+1 00:00. Un día incompleto es UNKNOWN y no se rellena.

## 3. Métricas por serie

| Métrica | Definición |
|---|---|
| `revisiones` | Diferencias de la media entre pasadas consecutivas; en el viento, el módulo del vector diferencia |
| `neto`, `variacion_total` | Última − primera; suma de \|revisión\| |
| `consistencia` | \|neto\| / variación total. Vale 1 en una deriva monótona y 0 en un vaivén puro. Sin ningún cambio no está definida (None) |
| `cambios_signo` | Fracción de revisiones consecutivas de sentido opuesto, entre las que superan ¼ del umbral. Es la idea de *jumpiness* de Zsótér, Buizza y Richardson (2009). Sin pares que superen ese mínimo, None |
| `pendiente_24h` | Mínimos cuadrados de la media frente a la hora del ciclo |
| `dispersion_tendencia` | Converge (final < 0,8 × inicial), diverge (> 1,2 ×), estable o UNKNOWN |
| `ultimo_salto_sobre_dispersion` | Última revisión / dispersión de la pasada anterior. Si pasa de 1, el salto sale de lo que el conjunto daba por posible |

**Clasificación:**
- **INSUFICIENTE:** menos de 3 pasadas.
- **ESTABLE:** variación total por debajo del umbral.
- **DERIVA:** consistencia ≥ 0,7 y \|neto\| ≥ umbral; indica el sentido.
- **OSCILA:** cambios de signo ≥ 0,5 y consistencia < 0,4.
- **MIXTA:** el resto.

**Umbrales (SUPUESTO, por revisar con datos reales):**

| Variable | Umbral |
|---|---|
| T y Td | 1 °C |
| Tw | 0,5 °C |
| HR | 10 % |
| Presión a nivel del mar | 2 hPa |
| Altura geopotencial | 20 m |
| Racha | 4 m/s |
| Viento | 3 m/s (vector) |
| Precipitación | 3 mm/día |
| Nieve | 3 cm/día |
| Isocero | 150 m |
| Gradiente 850–500 hPa | 0,5 °C/km |
| Columna helada y capa cálida | 0,25 (fracción de miembros) |

## 4. ¿Se puede predecir la próxima revisión?

En un sistema bien calibrado, las previsiones sucesivas de un mismo instante forman una **martingala**: la
siguiente revisión no se puede predecir y la última pasada es la mejor estimación. Extrapolar una deriva («si ha
ido enfriando, seguirá enfriando») es un error frecuente (Hamill 2003). Por eso el módulo **no extrapola ni da una
«revisión esperada»**: solo contrasta esa hipótesis con los datos.

**Dos contrastes por pista × modelo × variable × nivel:**
- **Autocorrelación** r de revisiones consecutivas. Si r es positivo, las revisiones son persistentes; si es
  negativo, hay vaivén.
- **Sesgo:** si la media de las revisiones es distinta de cero, las pasadas se corrigen siempre en el mismo sentido.
  Un Pearson resta la media y no lo detectaría.

**Tamaño efectivo:**
- Todos los puntos y horas válidas de una misma pasada comparten su error sinóptico, así que no son muestras
  independientes.
- n_ef es el número de ternas (para la autocorrelación) o de pares (para el sesgo) de pasadas distintas. No se
  multiplica por puntos ni por horas.
- Para el sesgo, primero se promedian las revisiones de cada par de pasadas.
- Con n_ef < 5, el veredicto es UNKNOWN.

**Comparaciones múltiples:** el nivel global del 5 % se reparte entre todas las pruebas del informe (Bonferroni).

**Comprobación por simulación (SUPUESTO de independencia entre réplicas, solo T a 850 hPa perturbada, el mismo dato
en todos los puntos):** se generaron paseos aleatorios, que son martingalas verdaderas, y se contó la fracción de
informes completos con algún falso positivo.

| Configuración | Réplicas | Informes con algún falso positivo | IC 95 % (Wilson) |
|---|---|---|---|
| 6 puntos, 8 pasadas | 40 | 2 (0,05) | 0,01–0,17 |
| 6 puntos, 20 pasadas | 40 | 0 | 0–0,09 |
| 1 punto, 20 pasadas | 40 | 0 | 0–0,09 |
| 6 puntos, 8 pasadas (verificación independiente) | 100 | 0 | 0–0,04 |
| 6 puntos, 20 pasadas (verificación independiente) | 100 | 1 | 0,002–0,05 |

La primera versión, que multiplicaba por puntos, llegaba al 61 % por prueba. La prueba
`test_paseo_aleatorio_con_varios_puntos_no_da_falso_positivo` fija un caso; la simulación completa no está en el
repositorio porque tarda varios minutos. No se ha probado con ruido independiente por punto ni con datos reales.

**Lectura:** si no se detecta nada, el veredicto es «compatible con martingala (no lo demuestra)». Una
autocorrelación o un sesgo detectados apuntan a un sesgo sistemático del modelo o a una asimilación lenta, y
merecen verificarse en el ledger frente a observaciones.

## 5. Uso

```bash
python scripts/nwp_evolucion.py analiza --root RUTA/capturas --pista perfiles --out evo.json --md evo.md
```

**Opciones:**
- `--modelo` limita el análisis a un modelo;
- `--paso-h` debe dividir 24.

**Salida:**
- un JSON con `fuente`, `excluidos`, `resumen` (con las señales destacadas), `martingala`, `multimodelo` y
  `series` (con cada pasada y su evolución);
- en `martingala`, por clave: `r`, `banda`, `sesgo_medio`, `t_sesgo`, `umbral_z`, `n_efectivo`, `n_pruebas` y el
  veredicto;
- un Markdown legible.

El módulo solo lee el archivo, nunca lo modifica. Las capturas sin ciclo verificado se excluyen y se listan.

### 5.1 Circuito con el archivo de NWP-05

`nwp-evolucion.yml` se lanza **al terminar bien cada captura archivada**: el job `evo` de `nwp-capture.yml` lo dispara en cuanto se sube el paquete, sin depender del cron de GitHub, con un cron diario a las 08:23 UTC como respaldo; también manual con `dias`. Motivo: entre el 1 y el 16-12-2026 GitHub solo lanzó unas 1,4 de las 4 capturas programadas al día, y el cron diario de NWP-EVO no llegó a dispararse nunca (OBSERVADO):

1. `nwp_archivo_release.py recuperar` baja de las releases `archivo-nwp-*` las capturas de los últimos N días
   (10 por defecto). Cada par tar + manifiesto se verifica **antes** de escribir nada:
   - el SHA-256 del tar frente al manifiesto y frente al `digest` de GitHub;
   - el SHA-256 de cada fichero;
   - solo ficheros regulares del manifiesto, sin rutas absolutas ni `..`, sin seguir enlaces ya presentes en el
     destino, con topes de tamaño y de número de entradas.

   Todo se valida antes de la primera escritura. Estos SHA-256 vienen de la misma release, así que detectan
   corrupción y subidas incompletas, **no** una manipulación por quien pueda escribir en las releases del repositorio.
2. Las capturas se funden en orden cronológico en un solo árbol. Nunca se sobrescribe: si dos capturas traen el
   mismo ciclo con bytes distintos, se queda la primera (la congelada antes) y el conflicto se declara.
3. `nwp_evolucion.py analiza` produce el informe. JSON, Markdown y balance de la recuperación quedan 30 días como
   artefacto `nwp-evolucion`, y el Markdown en el resumen del job.

Una captura que no verifica, o que falla al bajar o escribir, se excluye: el análisis sigue con el resto y el job
acaba en rojo. Sin ninguna captura recuperada, el job avisa: un análisis vacío es UNKNOWN, no estabilidad. Una captura sin su
manifiesto (subida interrumpida) se lista como incompleta. La programación solo corre con la captura activa
(`NWP_CAPTURE=activo` y `NWP_ARCHIVO=release`); a mano funciona siempre. Volumen: unos 5 MB por captura, unos
220 MB descargados por análisis de 10 días.

En local (repositorio público; el token es opcional):
```bash
python scripts/nwp_archivo_release.py recuperar --repo bionic0x/meteoportinatx --dest /ruta/rec --desde 20261201
python scripts/nwp_evolucion.py analiza --root /ruta/rec --md evo.md
```

**Primera prueba con datos reales (15-12-2026, OBSERVADO):** las dos capturas manuales archivadas (1 y 5 de
diciembre) se recuperaron verificadas: 28 ficheros, sin conflictos. El análisis usó 8 capturas de 4 modelos y 4
ciclos; todas las series salen INSUFICIENTE (hacen falta ≥ 3 pasadas por serie). Se excluyeron 18 capturas sin ciclo
verificado (GFS, AROME-France HD, ICON-EU, ICON-EU-EPS…): hoy solo los ensembles con ciclo detectado aportan
evolución. Ver §6.

## 6. Límites y siguiente paso

- **Casi sin datos reales.** Las pruebas (`tests/test_nwp_evolucion.py`, `tests/test_nwp_archivo_recuperar.py`)
  usan capturas sintéticas con el formato real; el archivo real solo tiene dos capturas manuales (§5.1). El primer
  análisis útil requiere activar la captura programada de NWP-05 y acumular al menos 3 pasadas por modelo. Para un
  veredicto de martingala con potencia, hacen falta semanas.
- **Modelos sin ciclo verificado.** NWP-05 guarda en `sin-ciclo/` las respuestas cuyo ciclo no puede fijar, y NWP-EVO
  las excluye para no mezclar pasadas. Las dos capturas archivadas de diciembre son anteriores a la detección de
  ciclo de los deterministas (`docs/NWP-CAPTURA.md` §3.1): en ellas quedan fuera GFS, AROME, ICON-EU e ICON-EU-EPS.
  Desde el 15-12-2026, ECMWF IFS, ICON-EU, AROME-France HD, AIFS y los perfiles con ciclo común entran como pasadas;
  los seamless con componentes desfasados (`MIXTO`) y ICON-EU-EPS (meta.json congelado) siguen fuera.
- Los umbrales son supuestos y no están calibrados.
- La clasificación es descriptiva: no dice qué pasada acertó. Eso solo lo puede decir el emparejamiento con
  observaciones en el ledger.
- Las sumas de cuantiles no se usan aquí: la dispersión es la del conjunto en cada ventana.
- La isocero es la de T seca. La cota de nieve con Tw ya la calcula F3 (`docs/RELIEVE-PREVISION.md`).
- **Propuesta (decide el titular):** cuando haya datos, añadir el informe al ciclo privado. Después, verificar en el
  ledger si las series en DERIVA o con «salto fuera de la dispersión» tienen más error que las ESTABLES.

**Referencias:**
- Zsótér, E., Buizza, R. y Richardson, D. (2009), *«Jumpiness» of the ECMWF and Met Office EPS control and
  ensemble-mean forecasts*, Mon. Wea. Rev. 137.
- Hamill, T. M. (2003), *Evaluating forecasters' rules of thumb: a study of d(prog)/dt*, Wea. Forecasting 18.
