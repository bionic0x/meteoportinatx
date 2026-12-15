# F3-C · Exposición de las carreteras a 10 días adaptada al relieve (EXPERIMENTAL)

**Estado:** implementado en sombra el 15-12-2026. **No es el estado de la vía ni un aviso.** Para eso están SCT, Bison Futé, Mobilitat Andorra e Inforoute 66. Coeficientes sin calibrar.

## 1. Por qué

La celda del ensemble ECMWF de 0,25° tiene la superficie a 1.827 m en la Cerdanya y a 2.101 m en Andorra, por encima de la mayoría de los trazados. Sin columna válida, la cota de nieve de esos tramos es UNKNOWN (OBSERVADO el 15-12-2026 en el prototipo).

## 2. Módulos

| # | Módulo | Dónde | Qué hace |
|---|---|---|---|
| 7 | Columnas válidas | `scripts/f3_carreteras.py`, `relieve_prevision.columna_valida` | Para cada muestra usa, de los 4 nodos de 0,25° que la rodean, el de superficie más alta por debajo de la muestra. Días 0–2: AROME-France HD por muestra (`arome_dias_0_2`) |
| 8 | Ventisca con abrigo de cada tramo | `build_abrigo_extra.py` y `build_abrigo_sector.py` (`abrigo_grados` en 475 muestras) | ≥ 3 h con viento a 700 hPa × *k*(abrigo de la muestra) ≥ 60 km/h y ≥ 2 cm en 48 h |
| 9 | Cubeta por muestra y niebla | `f3_carreteras.py` | Cubeta en cada muestra de cuenca con su propio CPI. Hielo por niebla o escarcha: ≥ 3 h con T ≤ 0 °C, HR ≥ 95 % y sin precipitación |
| 10 | Ledger de incidencias | `scripts/ledger_carreteras.py` | `capturar` guarda las incidencias meteorológicas de SCT, Bison Futé y Mobilitat; `comparar` calcula POD, FAR y CSI frente a la emisión anterior de F3-C |
| 11 | Fuentes y túneles | `src/pirineo_carreteras.py` (`parse_mobilitat`), `tuneles` en el JSON | Lector de Mobilitat Andorra con la fase de neu de cada vía. Km por el puerto y por el túnel (Envalira y Puymorens) |

**Resultado medido el 15-12 (OBSERVADO en la salida):**
- Desaparece el UNKNOWN de la D118 (0 de 17,4 km) y casi todo el del Puymorens (3,3 de 25,2 km) y la CG-2 (0,6 de 18,2 km).
- La N-260 Puigcerdà–La Seu y la N-154 Puigcerdà–Llívia siguen **UNKNOWN**: ningún nodo vecino tiene la superficie por debajo del fondo de la Cerdanya, de 1.050 a 1.200 m. Para esos tramos solo queda AROME, en los días 0–2.

## 3. Salida por vía y día

- `nieve`, `ventisca`, `rehielo` y `niebla`, cada uno con:
  - `p50_p90`: km de los tramos con alguna muestra marcada;
  - `por_tunel_p50_p90`: lo mismo sin el puerto que evita el túnel;
  - `p_algun_tramo`: fracción de miembros con algún tramo marcado;
  - `km_unknown`: km sin columna.

  Sin ninguna muestra con columna, el valor es "UNKNOWN", no 0 km.
- `nieve_punto_alto_cm_p10_p50_p90`: nieve acumulada en el punto más alto, con el factor de relieve B.
- `cubeta_noches`: mínima de cubeta por noche (mínimo entre muestras de cuenca) y probabilidad de bajar de −10 °C.
- `arome_dias_0_2`: km con ≥ 0,5 cm de nieve en AROME y km con dato.

## 4. Fuentes oficiales

- **Mobilitat Andorra:** HTML servido por el servidor; se lee con un lector propio (`html.parser`).
  - Rechaza el agente de usuario por defecto de Python (403), así que hay que usar `portinatx_degen.http_get`.
  - Si cambia el formato: UNKNOWN.
- **Inforoute 66:** mapa en JavaScript. Su servicio interno (`mod_turbolead/mod/inforoute/index.php`) responde `layer not found` a las capas pedidas desde fuera (OBSERVADO el 15-12-2026). Sigue **SIN_FEED**, con enlace. La D618 y la D118 no tienen fuente oficial automática, así que el ledger no las cuenta.
- **Túneles:** las bocas salen de la caja de las vías `tunnel=yes` de OpenStreetMap, así que son aproximadas. Tramos de puerto evitados: CG-2 del km 13,8 al 18,2 y RN20 del km 0,0 al 8,5.

## 5. Límites

- Trazados aproximados (±1–2 km). La nieve, el rehielo y la niebla son diagnósticos del modelo, no el estado de la calzada.
- No incluye la vialidad invernal: sal, quitanieves y cierres preventivos.
- Las incidencias oficiales no observan toda la meteorología: una vía sin incidencia puede haber tenido nieve.
- `ledger_carreteras.py capturar` no se programa solo: necesita un programador externo y almacenamiento persistente.
