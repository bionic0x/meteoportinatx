# Previsión experimental a 10 días con relieve · emisión 2026-12-15 08:40 UTC (congelada)

**Periodo:** del 15 al 24 de diciembre de 2026. Primera emisión con la fase 2 completa y revisada (`docs/RELIEVE-PREVISION.md` §2.1 bis y §4), con F3-C (`docs/CARRETERAS-F3C.md`). Las emisiones `20261215T0041Z` (PR #153) y `20261215T0053Z` (PR #155) se conservan tal cual, como registro del código de cada fase.

**Experimental, en sombra.** No es un aviso oficial ni el estado de las vías. Las probabilidades son frecuencias del ensemble, no probabilidades calibradas.

| Archivo | Contenido |
|---|---|
| `prevision.json` | F3, 11 estaciones: nieve bruto, A, B y C por cota; diagnóstico de relieve (nodo, barrera, tope); contraste con AROME en los días 0–2 (sin datos todavía); viento en cima y base; cubeta del Capcir; relleno AROME. Emitido a las 08:40 UTC; SHA-256 de las respuestas `ec856360ffb8c0ab…` |
| `carreteras.json` | F3-C, 13 vías. Emitido a las 08:41 UTC |
| `ventanas-innivacion.json` | Ventanas de innivación con perfil y, aparte, la referencia con gradiente fijo. Emitido a las 08:42 UTC |
| `observado-nieve.csv` | Plantilla: nieve **natural** nueva del 15 al 24-12 por base y techo. Sin rellenar = UNKNOWN |

**Para verificar** (a partir del 26-12):

```bash
python3 scripts/f3_verificar.py docs/datos/previsiones/20261215T0840Z/prevision.json \
    docs/datos/previsiones/20261215T0840Z/observado-nieve.csv
```

**Mediana a 10 días en el techo** (no verificada):

| Estación | Sin ajuste | B | C |
|---|---|---|---|
| Ordino-Arcalís | 114,3 cm | 164,4 cm | 148,3 cm |
| Les Angles | 41,3 cm | 53,0 cm | 45,4 cm |
| Pyrénées 2000 | 40,1 cm | 30,9 cm | 30,9 cm |
| Font-Romeu | 40,1 cm | 39,4 cm | 37,6 cm |

El nodo de Ordino-Arcalís está en el Ariège, tras 410 m de relieve: ninguna variante es fiable allí.

Ventanas de innivación en Masella a 1.900 m, noches del 15 y el 16: 0,02 y 0,28 con perfil, frente a 1,00 con gradiente fijo.
