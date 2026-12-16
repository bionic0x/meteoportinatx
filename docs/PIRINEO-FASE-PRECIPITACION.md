# Fase de la precipitación y glaciación de la nube (experimental)

**Estado:** EXPERIMENTAL · HIPÓTESIS sin calibrar · no es un aviso oficial ni sustituye a AEMET, Protección Civil, Meteocat, SMA ni Météo-France. Un dato ausente no significa calma: UNKNOWN no es cero.

## Por qué existe
La «cota de nieve» del motor se deducía solo del cero de bulbo húmedo (`cota_copo = Tw0 − 300 m`). Eso supone que la nube tiene hielo. Si el tope de la nube es más cálido que ~−10 °C no se forman copos: con T < 0 °C bajo la nube cae lluvia o llovizna engelante, y por encima de la isoterma de 0 °C puede no haber nieve «a ninguna cota». El 11-12-2026 un pronosticador del foro de seguimiento lo describió así (isocero a 1900–2100 m, nieve solo donde la nube llegaba a ~4500 m). **Es un relato de un episodio, no una calibración** (UNKNOWN: literatura aplicable).

## Qué hace el motor (`src/pirineo_fase.py`, `src/pirineo.py`, `scripts/f3_prevision10d.py`)
1. **Nube.** Con los niveles 925–500 hPa y la superficie del modelo estima base y tope (intervalo, no punto: 5 niveles dan ±600–750 m) y la T del tope.
2. **Glaciación**, siempre un estado: `probable` / `dudosa` / `improbable` / `UNKNOWN`. Nunca «segura». Con tope no acotable (HR ausente, faltan niveles ≤600 hPa) es UNKNOWN, no «improbable».
3. **Fase por cota** (1500, 1800, 2100, 2400 m y superficie del modelo): `nieve`, `mixta`, `lluvia`, `lluvia_engelante`, `llovizna_engelante`, `hielo_granulado_posible`, `sin_precipitacion`, `UNKNOWN`. Con glaciación dudosa se evalúan las dos hipótesis; si difieren la fase es UNKNOWN con `candidatas`, nunca un promedio.
4. **Cotas heredadas** (`cota_copo_m`, `cota_cuajado_m`, `cota_acum_m`): siguen igual con glaciación probable. Con nube sin hielo (`cota_estado = SIN_HIELO`) o capa cálida pasan a `null` con su motivo. Si Tw0 está recortado a la superficie del modelo (`CENSURADA_SUPERFICIE`) nunca se publica una cota bajo el terreno.
5. **`riesgo_engelante_estado`**: `si_segun_modelo` / `posible` / `no_segun_modelo` / `UNKNOWN`. `riesgo_engelante` (bool) se mantiene por compatibilidad y solo es `true` cuando el modelo lo da como hecho.
6. **Interacciones (solo modelo):** efecto del föhn por hora (Tw a sotavento, T − Tw, ΔTw con la Tw de barlovento reducida a la altitud de sotavento con 6 K/km de convención, `favorable_nieve_producida` si Tw ≤ −2 °C, `viento_limita_produccion` con v700 ≥ 36 km/h); índice de evaporación bajo la base de la nube (la Tw ya contiene ese enfriamiento: no se suma); régimen de Froude; patrón de advección térmica por cizalladura 700→500 hPa.
7. **F3 (ensemble IFS de 51 miembros):** pide 600 y 500 hPa; la precipitación con Tw ≤ 0,5 °C bajo una nube sin hielo no cuenta como nieve (`mm_sin_hielo_p50_p90`); añade `nieve_cm_solo_glaciacion_probable_p10_p50_p90`, `mm_engelante_p50_p90`, `p_engelante_segun_modelo` y `p_engelante_posible`. Son frecuencias del conjunto, no probabilidades calibradas.

## Qué NO afirma (límites)
- **No** afirma «hay lluvia engelante»: solo «posible según el modelo». No hay observación de fase en el repositorio.
- **No** clasifica frentes. El patrón de advección solo dice «compatible con» y se declara `no_concluyente` si la cizalladura y la tendencia de T850 discrepan. Que un frente cálido dé más engelante y uno frío más nieve es una tendencia general, no una regla del motor.
- **No** da una cota si faltan datos de nube: UNKNOWN, no 0.
- «Sin cota» **no** significa «sin peligro»: la lluvia engelante y el hielo siguen siendo peligros.
- **No** da órdenes operativas ni volúmenes de producción.
- Los umbrales (−15 °C, −10 °C, HR 90 %, áreas de fusión) son **HIPÓTESIS**, registrados en `knowledge_base.PRIORS`; un solo episodio no los calibra. Falsificador: un episodio con fase observada de nieve y tope más cálido que el umbral.
- **No conectado:** `foehn_fondo_frio` (föhn sobre el aire frío residual de la cubeta) está implementado y probado, pero no se alimenta aún desde la cubeta fría. El multimodelo `nwp_experimental_10d.py` y `pirineo_meta.py` (campo `snowfall` del proveedor) siguen sin esta lógica.
- La fusión por intensidad (`cota_efectiva` de `pirineo_orografia`) no se recalcula aquí: se mantiene aparte.

## Cambio de contrato (aditivo)
Campos nuevos en cada hora del perfil: `cota_estado`, `cota_condicion`, `glaciacion`, `nube`, `fase_cotas`, `riesgo_engelante_estado`, `regimen_froude`, `adveccion`, `froude_capa_hpa`, `riesgo_engelante_mecanismo`. En los hits de föhn: `efecto`. `point_snow_levels` añade `riesgo_engelante_estado`, `cota_estado`, `cota_condicion` y `glaciacion`. Cambia de significado: `cota_copo_m` es `null` también con nube sin hielo, y la interfaz ya no pinta nieve en todo el relieve cuando es `null`.

## Revisión independiente (12-12-2026): correcciones y límites que siguen abiertos

Corregido tras la revisión de código: una cota censurada («≤ superficie del modelo») ya no se usa para declarar que un punto bajo está «por debajo de la cota» (`sobre_cota_copo` queda en `null`); en la divisoria se agrega el riesgo de lluvia engelante de **ambos** perfiles (el peor estado), no solo del perfil de la cota más baja; con glaciación sin verificar se evalúan las dos hipótesis (hielo y sin hielo) y, si dan fases distintas, la fase es UNKNOWN; una nube «improbable» sin precipitación evaluable pasa a «dudosa» (UNKNOWN no es cero); la tarjeta de decisión usa el estado tri-estado y ya no afirma «capa cálida» sin capa cálida; F3 tolera que la API no sirva 600/500 hPa (glaciación UNKNOWN, no error).

Siguen abiertos (no corregidos en este cambio): `estado: "UNKNOWN"` de `cotas` aún no distingue «sin cota» de «sin dato» en la UI/observatorio; traducción de los valores de fase en `#now-kv`; `pirineo_core.schema.json` no documenta los campos nuevos; ~340 kB extra de JSON por ciclo (medidos con un perfil sintético); `sin_precipitacion` por cota sobre el tope de nube estimado; estado «sin contraste» de la advección en las primeras 6 h. La API de Open-Meteo sirvió 600/500 hPa del ensemble ECMWF en la ejecución real del 12-12 (OBSERVADO), pero no hay prueba automática contra la API.

## Revisión 16 dic 2026: Froude en puntos altos y engelante por mecanismo

Cambio motivado por el análisis independiente de la previsión 16–23 dic (experimental, sin calibrar).

- **Froude sin 850 hPa.** En puntos cuya superficie del modelo queda sobre el nivel de 850 hPa (p. ej. 1,80 E, Capcir) el perfil norte no tenía Froude. Ahora la N se calcula con la pareja 700–600 hPa (o 700–500) y se declara en `froude_capa_hpa`. Es una N de capa más alta: no es comparable estrictamente con la de 850–700, y la altura de referencia h = 1000 m sigue siendo una convención. Sin 700 hPa o sin capa superior sigue siendo UNKNOWN (no 0).
- **Engelante por mecanismo.** La rama «sin hielo en la nube» daba `lluvia_engelante` siempre que T ≤ 0 aunque no hubiera capa cálida, y se contaba como «según el modelo». Ahora esa fase lleva `mecanismo: subenfriada_sin_hielo` y se trata como **posible** (`riesgo_engelante_estado = "posible"`, `riesgo_engelante_mecanismo`). «Según el modelo» queda reservado al engelante clásico (capa cálida sobre aire bajo cero). En F3: `p_engelante_segun_modelo` y `mm_engelante_*` son solo el clásico; las nuevas `p_engelante_subenfriada_sin_capa_calida` y `mm_engelante_subenfriada_*` recogen la hipótesis; `p_engelante_posible` suma ambas.
- **Efecto en la previsión 16–23 dic:** el engelante clásico da 0 en Masella, Font-Romeu y Ordino todos los días; la hipótesis subenfriada llega a 0,2–0,6 en los días NW. Sigue sin verificarse con observaciones; el umbral de glaciación (−10…−15 °C) es una prioridad HIPÓTESIS.
- **No cubierto:** la cota de nieve se rehízo solo en la página de visualización (fracción de precipitación como nieve por altitud), no en el motor.
- **Aviso de compatibilidad (F3):** desde esta revisión `p_engelante_segun_modelo` y `mm_engelante_*` miden solo el engelante clásico. Las previsiones publicadas antes (p. ej. `docs/datos/previsiones/20261215T*`) usaban el significado anterior (incluía la hipótesis subenfriada): no se pueden comparar en serie sin sumar `p_engelante_subenfriada_sin_capa_calida`. El esquema no lleva versión. Un punto sin capa cálida pasa de `riesgo_engelante: true` / «si_segun_modelo» a `false` / «posible»: la alerta se degrada a propósito (hipótesis sin calibrar).
