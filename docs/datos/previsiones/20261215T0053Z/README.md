# Previsión experimental a 10 días con relieve · emisión 2026-12-15 00:53 UTC (congelada)

**Periodo:** del 15 al 24 de diciembre de 2026. Primera emisión congelada con los módulos de relieve tras la revisión independiente (`docs/RELIEVE-PREVISION.md` §4) y con F3-C (`docs/CARRETERAS-F3C.md`). La `20261215T0041Z` (PR #153) queda congelada tal cual, como registro del código anterior a la revisión; para medir el relieve, verifica esta.

**Experimental, en sombra.** No es un aviso oficial ni el estado de las vías. Las probabilidades son frecuencias del ensemble, no probabilidades calibradas.

| Archivo | Contenido |
|---|---|
| `prevision.json` | F3, 11 estaciones: nieve bruto, A y B por cota; diagnóstico de A en el tope; viento en cima y base; cubeta del Capcir (anclada a la superficie del modelo); relleno AROME en los días 0–2. Emitido a las 00:53 UTC; SHA-256 de las respuestas `6022df6fbf793c1c…` |
| `carreteras.json` | F3-C, 13 vías (sin la D613 de Pailhères, cerrada en invierno). Emitido a las 00:56 UTC |
| `ventanas-innivacion.json` | Ventanas de innivación con perfil y, aparte, la referencia con gradiente fijo. Emitido a las 00:56 UTC |
| `observado-nieve.csv` | Plantilla: nieve **natural** nueva del 15 al 24-12 por base y techo. Sin rellenar = UNKNOWN |

**Para verificar** (a partir del 26-12):

```bash
python3 scripts/f3_verificar.py docs/datos/previsiones/20261215T0053Z/prevision.json \
    docs/datos/previsiones/20261215T0053Z/observado-nieve.csv
```

Si el periodo cubre los 10 días, se usan los cuantiles del total por miembro. Con menos de 5 filas con dato el veredicto es INSUFICIENTE.

**Lo que muestra (no verificado).** Mediana a 10 días en el techo, sin ajuste → variante B:

| Estación | Sin ajuste | Variante B |
|---|---|---|
| Les Angles | 36,6 cm | 46,8 cm |
| Pyrénées 2000 | 34,8 cm | 29,2 cm |
| Font-Romeu | 34,8 cm | 36,1 cm |
| Ordino-Arcalís | 97,9 cm | 144,4 cm (×1,47) |

Lo de Ordino-Arcalís es el caso más claro de posible doble conteo, y el primero que hay que contrastar.

Ventanas de innivación en Masella a 1.900 m, noches del 15 y el 16: 0,07 y 0,22 con perfil, frente a 0,99 y 0,99 con gradiente fijo.
