# F3-C · Exposición de las carreteras a 10 días adaptada al relieve (EXPERIMENTAL)

**Estado:** implementado en sombra el 15-12-2026. **No es el estado de la vía ni un aviso.** Para eso están SCT, Bison Futé, Mobilitat Andorra e Inforoute 66. Coeficientes sin calibrar.

## 1. Por qué

La celda del ensemble ECMWF de 0,25° tiene la superficie a 1.827 m en la Cerdanya y a 2.101 m en Andorra, por encima de la mayoría de los trazados. Sin columna válida, la cota de nieve de esos tramos es UNKNOWN (OBSERVADO el 15-12-2026 en el prototipo).

## 2. Módulos

| # | Módulo | Dónde | Qué hace |
|---|---|---|---|
| 7 | Columnas válidas | `scripts/f3_carreteras.py`, `relieve_prevision.columna_valida` | Para cada muestra usa, de los 4 nodos de 0,25° que la rodean, el de superficie más alta por debajo de la muestra. Días 0–2: AROME-France HD por muestra (`arome_dias_0_2`) |
| 8 | Ventisca con abrigo de cada tramo | `build_abrigo_extra.py` y `build_abrigo_sector.py` (`abrigo_grados` en 475 muestras) | ≥ 3 h **seguidas** con viento a 700 hPa × *k*(abrigo de la muestra) ≥ 60 km/h, T ≤ −2 °C y ≥ 2 cm de nieve **seca** (caída desde el último mojado) en 48 h |
| 9b | Rehielo con nubosidad | `f3_carreteras.py` | Hasta 12 h tras agua o fusión: T ≤ −1 °C con nubosidad ≤ 50 %, o T ≤ −3 °C con cualquier nubosidad. Sin nubosidad conocida y entre −1 y −3 °C: UNKNOWN |
| 9 | Cubeta por muestra y niebla | `f3_carreteras.py` | Cubeta en cada muestra de cuenca con su propio CPI, menos la inversión que ya trae el perfil; solo noches completas. Escarcha o niebla: ≥ 3 h sin precipitación con T ≤ 0 °C y saturación sobre hielo o HR ≥ 95 % |
| 10 | Ledger de incidencias | `scripts/ledger_carreteras.py` | `capturar` guarda las incidencias meteorológicas de SCT, Bison Futé y Mobilitat; `comparar` calcula POD, FAR y CSI frente a la emisión anterior de F3-C |
| 11 | Fuentes y túneles | `src/pirineo_carreteras.py` (`parse_mobilitat`), `tuneles` en el JSON | Lector de Mobilitat Andorra con la fase de neu de cada vía. Km por el puerto y por el túnel (Envalira y Puymorens) |

**Resultado medido el 15-12 (emisión `20261215T0840Z`; OBSERVADO en la salida):**
- Desaparece el UNKNOWN de la D118 (0 de 17,4 km) y casi todo el del Puymorens (3,9 de 25,2 km) y la CG-2 (1,1 de 18,2 km).
- La RN20 del Ariège, la C-16, la N-260 de Toses, la RN116 y la CG-3 tienen más de un 25 % de km sin dato. Salen como **PARCIAL**: la cifra se publica como cota inferior, no como valor.
- La N-260 Puigcerdà–La Seu y la N-154 Puigcerdà–Llívia siguen **UNKNOWN**: ningún nodo vecino tiene la superficie por debajo del fondo de la Cerdanya, de 1.050 a 1.200 m. Para esos tramos solo queda AROME, en los días 0–2.

## 3. Salida por vía y día

- `nieve`, `ventisca`, `rehielo` y `niebla`, cada uno con:
  - `p50_p90`: km de los tramos con alguna muestra marcada;
  - `por_tunel_p50_p90`: lo mismo sin el puerto que evita el túnel;
  - `p_algun_tramo`: fracción de miembros con algún tramo marcado;
  - `km_unknown`: mediana de km sin dato. Cuenta un tramo con cualquiera de sus dos extremos sin columna o sin dato ese día (precipitación, viento).

  Con más de un 25 % de km sin dato, el valor es "UNKNOWN", con `cota_inferior_p50_p90` y `estado: PARCIAL`. Sin ninguna muestra con columna, todo es "UNKNOWN". Nunca se publica 0 km por falta de datos.
- `nieve_punto_alto_cm_p10_p50_p90`: nieve acumulada en el punto más alto, con el factor de relieve C (relieve residual; B si la muestra no tiene tabla residual). Los miembros sin dato quedan fuera; con menos de la mitad, el valor es UNKNOWN.
- `cubeta_noches`: mínima de cubeta por noche (mínimo entre muestras de cuenca), con los miembros usados, el estado y la probabilidad de bajar de −10 °C.
- `nieve_horas_miembro_muestra_sin_factor_relieve` (en `diario`, solo si no es 0): horas × miembro × muestra de ese día con nieve calculada sin factor de relieve, porque la muestra no tiene forzamiento válido. En esas horas se usa la nieve bruta del modelo (×1); el campo lo declara en vez de ocultarlo.
- `arome_dias_0_2`: por día, `km_nieve` (≥ 0,5 cm de nieve en AROME) y `km_con_dato`, con el mismo criterio que `resumen_km`: un tramo tiene dato si sus dos extremos lo tienen, y nieve si alguno llega al umbral. Si la vía tiene túnel, también `km_nieve_por_tunel` y `km_con_dato_por_tunel`, sin el tramo de puerto evitado. Una muestra sin precipitación o sin Tw conocida no es dato (no cuenta como 0 cm). Con más de un 25 % de km sin dato, `km_nieve` es "UNKNOWN", con `cota_inferior_km_nieve` y `estado: PARCIAL`.

## 4. Fuentes oficiales

- **Mobilitat Andorra:** HTML servido por el servidor; se lee con un lector propio (`html.parser`). La fase verd es circulación normal y no cuenta como evento.
  - Rechaza el agente de usuario por defecto de Python (403), así que hay que usar `portinatx_degen.http_get`.
  - Si cambia el formato: UNKNOWN.
- **Inforoute 66:** mapa en JavaScript. Su servicio interno (`mod_turbolead/mod/inforoute/index.php`) responde `HTTP 404 {"error":"layer not found"}` a las cuatro capas que declara la página (OBSERVADO en `docs/datos/sondeos/sondeo-20261215.json`, `scripts/sondeo_fuentes.py`). Sigue **SIN_FEED**, con enlace. La D618 y la D118 no tienen fuente oficial automática, así que el ledger no las cuenta.
- **Túneles:** las bocas salen de la caja de las vías `tunnel=yes` de OpenStreetMap, así que son aproximadas. Tramos de puerto evitados: CG-2 del km 13,8 al 18,2 y RN20 del km 0,0 al 8,5.

## 5. Límites
- Ventisca con el viento a 700 hPa: es viento de atmósfera libre. Sirve en puertos de cresta, pero en valle sobrestima y no ve el encauzamiento en los collados (*k* ≤ 1 nunca aumenta el viento).
- Rehielo y escarcha se calculan con la temperatura del aire, no de la calzada. Se espera exceso de rehielo (sin secado ni sal) y defecto de escarcha de cielo despejado.

- Trazados aproximados (±1–2 km). La nieve, el rehielo y la niebla son diagnósticos del modelo, no el estado de la calzada.
- No incluye la vialidad invernal: sal, quitanieves y cierres preventivos.
- Las incidencias oficiales no observan toda la meteorología: una vía sin incidencia puede haber tenido nieve.
- `ledger_carreteras.py capturar` no se programa solo: necesita un programador externo y almacenamiento persistente.
