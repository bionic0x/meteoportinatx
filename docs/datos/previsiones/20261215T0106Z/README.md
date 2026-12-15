# Previsión experimental a 10 días con relieve · emisión 2026-12-15 01:06 UTC (congelada)

**Periodo:** del 15 al 24 de diciembre de 2026. Primera emisión con todos los módulos de relieve: la variante C (relieve residual), la barrera con el nodo, el contraste con AROME y los arreglos de la revisión independiente (`docs/RELIEVE-PREVISION.md` §2.1 bis y §4). Incluye también F3-C (`docs/CARRETERAS-F3C.md`). Las emisiones `20261215T0041Z` (PR #153) y `20261215T0053Z` (PR #155) se conservan tal cual, como registro del código de cada fase.

**Experimental, en sombra.** No es un aviso oficial ni el estado de las vías. Las probabilidades son frecuencias del ensemble, no probabilidades calibradas.

| Archivo | Contenido |
|---|---|
| `prevision.json` | F3, 11 estaciones: nieve bruto, A, B y C por cota; diagnóstico de relieve (nodo, barrera, tope); contraste con AROME en los días 0–2; viento en cima y base; cubeta del Capcir; relleno AROME. Emitido a las 01:06 UTC; SHA-256 de las respuestas `d2859c4f294c6a6a…` |
| `carreteras.json` | F3-C, 13 vías. Emitido a las 01:07 UTC |
| `ventanas-innivacion.json` | Ventanas de innivación con perfil y, aparte, la referencia con gradiente fijo. Emitido a las 01:07 UTC |
| `observado-nieve.csv` | Plantilla: nieve **natural** nueva del 15 al 24-12 por base y techo. Sin rellenar = UNKNOWN |

**Para verificar** (a partir del 26-12):

```bash
python3 scripts/f3_verificar.py docs/datos/previsiones/20261215T0106Z/prevision.json \
    docs/datos/previsiones/20261215T0106Z/observado-nieve.csv
```

Compara bruto, A, B y C. Con menos de 5 filas con dato, el veredicto es INSUFICIENTE.

**Mediana a 10 días en el techo** (no verificada):

| Estación | Sin ajuste | B | C |
|---|---|---|---|
| Ordino-Arcalís | 97,9 cm | 144,4 cm | 127,4 cm |
| Les Angles | 36,6 cm | 46,8 cm | 41,3 cm |
| Pyrénées 2000 | 34,8 cm | 29,2 cm | 25,3 cm |
| Font-Romeu | 34,8 cm | 36,1 cm | 25,3 cm |

Ordino-Arcalís usa un nodo del Ariège, tras 410 m de relieve: A y B no son fiables y C solo reduce el problema, no lo resuelve.

Ventanas de innivación en Masella a 1.900 m, noches del 15 y el 16: 0,05 y 0,39 con perfil, frente a 0,99 con gradiente fijo.
