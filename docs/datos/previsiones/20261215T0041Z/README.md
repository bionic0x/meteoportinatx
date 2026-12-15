# Previsión experimental a 10 días con relieve · emisión 2026-12-15 00:41 UTC (congelada)

**Periodo:** del 15 al 24 de diciembre de 2026. Es la primera emisión de F3 con los módulos de relieve (`docs/RELIEVE-PREVISION.md`) y de F3-C (`docs/CARRETERAS-F3C.md`).

**Experimental, en sombra.** No es un aviso oficial ni el estado de las vías. Las probabilidades son frecuencias del ensemble, no probabilidades calibradas.

| Archivo | Contenido |
|---|---|
| `prevision.json` | F3, 11 estaciones: nieve bruto, A y B por cota; viento en cima y base; cubeta del Capcir; relleno AROME en los días 0–2. Emitido a las 00:41 UTC; SHA-256 de las respuestas `0ecd38d84822e564…` |
| `carreteras.json` | F3-C, 13 vías (sin la D613 de Pailhères, cerrada en invierno). Emitido a las 00:42 UTC |
| `observado-nieve.csv` | Plantilla para verificar: nieve **natural** nueva del 15 al 24-12 por base y techo. Sin rellenar = UNKNOWN |

**Para verificar** (a partir del 26-12):

```bash
python3 scripts/f3_verificar.py docs/datos/previsiones/20261215T0041Z/prevision.json \
    docs/datos/previsiones/20261215T0041Z/observado-nieve.csv
```

Con menos de 5 filas con dato, el veredicto es INSUFICIENTE: no se declara si A o B mejoran al modelo sin ajuste.

**Lo que esta emisión ya muestra (no verificado):** con flujo del noroeste, el relieve separa estaciones que el modelo pone en la misma celda. Mediana a 10 días en el techo, sin ajuste → variante B:

| Estación | Sin ajuste | Variante B |
|---|---|---|
| Les Angles | 36,6 cm | 46,8 cm |
| Pyrénées 2000 | 34,8 cm | 28,9 cm |
| Font-Romeu | 34,8 cm | 35,4 cm |
| Ordino-Arcalís | 97,9 cm | 144,4 cm |

La subida de Ordino-Arcalís se debe al tope del realce y es la cifra que más necesita contraste.
