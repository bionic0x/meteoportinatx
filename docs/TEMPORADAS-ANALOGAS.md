# Temporadas de nieve análogas frente a El Niño y la NAO

**EXPERIMENTAL.** Este análisis es climatológico. No es un pronóstico estacional ni un aviso. Las «probabilidades» y lecturas que aparecen son estimaciones de diagnóstico, no calibradas.

**Pregunta de partida.** Si 2025-26 fue «la mejor temporada desde 1996», ¿cómo fueron 1995-96, 1996-97 y 1997-98? ¿Qué papel tienen El Niño (también el Súper Niño), la corriente en chorro y el Atlántico Norte? ¿Qué cabe esperar de 2026-27, con El Niño más fuerte de la serie?

- **Datos:** `docs/datos/temporadas/` (`reanalisis.json`, `xema.json`, `mf.json`, `aemet_la_molina.json`).
- **Script:** `scripts/temporadas_nieve.py`.
- **Pruebas:** `tests/test_temporadas_nieve.py`.
- **Flujo de La Molina:** `.github/workflows/temporadas-aemet.yml`, que usa la clave de AEMET guardada como secreto del repositorio.

## 1. Fuentes y método

| Fuente | Qué aporta | Periodo |
|---|---|---|
| ERA5, cuadrícula de 0,25°, vía Open-Meteo | Precipitación en las celdas de Arcalís, Grandvalira, Masella y Font-Romeu | 1979-80 a 2025-26 (47 temporadas) |
| ERA5-Land, cuadrícula de 0,1° | Espesor de nieve y temperatura en esas celdas y en las de las estaciones de Meteocat | 1979-80 a 2025-26 |
| NOAA CPC | NAO mensual normalizada; ONI | 1950 a hoy |
| Meteocat, estaciones automáticas (variable 38) | Espesor de nieve medido en 12 estaciones nivológicas | 2009-10 a 2025-26 |
| Météo-France QUOT 66 y 09 (NEIGETOT06), Licence Ouverte | Espesor de nieve medido a las 06 en Capcir, Cerdagne, Canigó y Ariège | Según estación, desde 1961 |
| AEMET OpenData, estación 9585 La Molina (1.699 m) | Precipitación, temperatura y días de nieve mensuales | 1956 a hoy, con lagunas |

**Definiciones:**
- **Temporada:** de noviembre a abril. «1996-97» va de noviembre de 1996 a abril de 1997.
- **Espesor medio:** media de diciembre a abril.
- **Puesto #1:** la temporada con más (precipitación, nieve o días de nieve) de la serie de esa estación o celda. En temperatura, #1 es la más cálida.

**Límites:**
- **Reanálisis.**
  - ERA5 suaviza el relieve.
  - Las cotas de las celdas no son las de las estaciones de esquí: precipitación entre 1.324 y 1.845 m; nieve entre 1.354 y 2.247 m.
  - Los valores absolutos del espesor de ERA5-Land no sirven a la cota de una estación; lo que vale es el orden de las temporadas (ver §3).
- **Significación estadística.** Con 47 temporadas, |r| > 0,29 es significativo al 95 %; con 17, ρ > 0,48.
- **Variable 38 de Meteocat.** El catálogo la declara en cm, pero viene en **mm hasta el 14-11-2021** y en cm desde el 15-11-2021. Es el mismo corte que corrige `scripts/sepi/fetch_data.py`; aquí lo hace `gneu_cm()`. Sin la corrección, Malniu tendría 7,7 m de nieve el 10-feb-2014.
- **AEMET no publica el espesor de nieve** en sus valores climatológicos. Para La Molina se usan los días de nieve. Solo hay 16 temporadas completas: 1967-68, 1973-74 a 1975-76, 1985-86 y 1987-88 a 1996-97, y 2025-26. Cada campo usa solo las temporadas con sus 6 meses completos.
- **Météo-France: un día sin valor de espesor se descarta, no se cuenta como 0.** Las estaciones usadas sí registran ceros los días sin nieve, así que el riesgo de inflar la media es bajo, aunque no nulo.
- **No se aplica el filtro de rampas espurias de `scripts/sepi/phase01.py`** a los espesores de Meteocat. La media diaria de 48 lecturas atenúa los picos aislados.

## 2. Resultados del reanálisis (47 temporadas)

Precipitación en mm en la celda de Grandvalira, separada en principio (noviembre a enero) y final (febrero a abril). Nieve: espesor medio de ERA5-Land.

| Temporada | NAO dic-feb | ONI dic-feb | Grandvalira noviembre a enero | Grandvalira febrero a abril | Nieve Grandvalira | Nieve Font-Romeu |
|---|---|---|---|---|---|---|
| Media 1979-2026 | — | — | 213 | 211 | 47 cm | 19 cm |
| 1995-96 | −0,62 | −0,9 | 301 | 230 | 76 (#9) | 27 (#12) |
| **1996-97** | −0,07 | −0,4 | **476 (#1)** | **62 (la más seca, #47)** | 68 (#11) | 38 (#7) |
| 1997-98 | −0,23 | **+2,2** | 225 | 161 | 26 (#36) | 4 (#43) |
| 2015-16 | +1,31 | **+2,5** | 167 | 214 | 44 (#27) | 7 (#35) |
| 2023-24 | +1,08 | +1,8 | 150 | 276 | 9 (#46) | 5 (#40) |
| **2025-26** | −0,11 | −0,4 | 329 (#3) | 342 (#3) | 66 (#12) | 52 (#2) |

**Lectura:**
- **1996-97** fue la temporada con el principio más húmedo de la serie (#1–2 en las cuatro celdas). Le siguió el febrero a abril más seco de la serie en las cuatro celdas, y fue una de las más cálidas.
- **2025-26** fue la temporada con más precipitación de la serie en Grandvalira y Font-Romeu. 1995-96 fue la #1 solo en la celda de Masella.
- **Los Niños fuertes de la serie** (1997-98, 2015-16 y 2023-24) quedan en la mitad baja o al fondo en nieve. 2023-24 fue la más cálida de la serie en tres de las cuatro celdas y la segunda en Arcalís.

**Correlaciones (1979-2026).** NAO de diciembre a febrero y ONI frente a cada variable de noviembre a abril:

| Celda | NAO frente a precipitación | NAO frente a nieve | ONI frente a precipitación | ONI frente a nieve |
|---|---|---|---|---|
| Arcalís | +0,13 | −0,07 | −0,02 | −0,06 |
| Grandvalira | 0,00 | −0,10 | −0,04 | −0,07 |
| Masella | −0,20 | −0,30 | 0,00 | −0,07 |
| Font-Romeu | +0,01 | −0,17 | −0,07 | −0,13 |

- **El Niño no explica la precipitación** de la temporada en esta zona.
- **La NAO tiene una señal débil:** con NAO negativa hay algo más de nieve. Solo en la celda de Masella supera por poco el umbral (−0,30 frente a 0,29). Con 16 contrastes sin corregir por comparaciones múltiples, cabe esperar un falso positivo, así que no se toma como señal robusta.
- **El Pirineo oriental depende mucho del levante y de las bajas mediterráneas**, que el índice NAO no recoge. 2017-18, con NAO +1,30, fue la #4 en nieve de Arcalís.

## 3. ¿Ordena el reanálisis las temporadas como la nieve medida? (Meteocat, 2009-10 a 2025-26)

| Estación | Altitud | ρ con ERA5-Land | Puesto 2025-26 (observado) | Las tres temporadas con más nieve observada |
|---|---|---|---|---|
| Núria (DG) | 1.971 m | 0,79 | **#1** (60 cm) | 2025-26, 2017-18, 2016-17 |
| Cadí Nord (Z9) | 2.145 m | 0,75 | **#1** (121 cm) | 2025-26, 2019-20, 2017-18 |
| Malniu (Z3) | 2.229 m | 0,87 | **#2** (56 cm) | 2017-18, 2025-26, 2012-13 |
| Ulldeter (Z4 + ZC) | 2.413 m | 0,37 | **#2** (60 cm) | 2019-20, 2025-26, 2011-12 |
| Espot (Z7) | 2.519 m | −0,03 | #2 | 2016-17, 2025-26, 2019-20 |
| Lac Redon (VS) | 2.245 m | 0,88 | #5 | 2012-13, 2017-18, 2013-14 |
| Bonaigua (Z1) | 2.262 m | 0,85 | #6 | 2012-13, 2013-14, 2017-18 |
| Certascan (Z5) | 2.398 m | 0,71 | #6 | 2013-14, 2012-13, 2017-18 |
| Sasseuva (Z6) | 2.226 m | 0,73 | #6 | 2017-18, 2012-13, 2013-14 |
| Boí (Z2) | 2.537 m | 0,57 | #7 | 2017-18, 2013-14, 2009-10 |

- **El reanálisis ordena bien las temporadas en 8 de 12 estaciones.** Falla en crestas expuestas al viento (Espot, Salòria, Ulldeter, Port del Comte), donde manda la nieve que el viento arrastra y acumula.
- **2025-26 fue la mejor temporada medida desde 2009 en el Pirineo oriental catalán.** En Aran y Pallars fue buena, pero no excepcional.

## 4. Las temporadas de los años noventa, medidas (Météo-France y AEMET)

Espesor medio de diciembre a abril a las 06, en cm, con su puesto dentro de la serie de cada estación.

| Estación | Altitud | Serie | 1995-96 | 1996-97 | 1997-98 | 2015-16 | 2023-24 | 2025-26 |
|---|---|---|---|---|---|---|---|---|
| Font-Romeu | 1.964 m | 1983-84 a 1996-97 (14) | 45 (#2) | 32 (#4) | — | — | — | — |
| Les Angles | 2.108 m | 1989-90 a 2014-15 (24) | 68 (#6) | 74 (#5) | 42 (#14) | — | — | — |
| Formiguères | 1.530 m | 1982-83 a 2004-05 (23) | 11 (#7) | 9 (#9) | 2 (#21) | — | — | — |
| Formiguères | 1.495 m | 2005-06 a 2025-26 (19) | — | — | — | — | 2 (#18) | 14 (#2) |
| Canigou (nivose) | 2.160 m | 1996-97 a 2025-26 (27) | — | 128 (#5) | — | 32 (#21) | 6 (**#27, la peor**) | 150 (#2) |
| Puigmal (nivose) | 2.461 m | 2009-10 a 2025-26 (17) | — | — | — | 77 (#13) | 19 (**#17, la peor**) | 169 (#3) |
| Font-Romeu Galinera | 2.144 m | 2007-08 a 2025-26 (9) | — | — | — | — | — | 127 (#1) |
| L'Hospitalet | 1.425 m | 1961-62 a 2004-05 (43) | 10 (#24) | 3 (#40) | 2 (**#43, la peor**) | — | — | — |
| Beille | 1.789 m | 1991-92 a 2025-26 (31) | 45 (#19) | 20 (#30) | 28 (#25) | 46 (#18) | — | 67 (#11) |
| Port d'Aula (nivose) | 2.140 m | 1995-96 a 2025-26 (28) | 152 (#9) | 156 (#8) | 112 (#18) | 123 (#15) | 56 (**#28, la peor**) | 179 (#7) |

**La Molina, estación 9585 de AEMET, 1.699 m:**

| Temporada | Precipitación (46 temporadas) | Temperatura (43 temporadas; #1 = la más cálida) | Días de nieve (16 temporadas) |
|---|---|---|---|
| 1995-96 | 859 mm (#2, tras 1958-59) | 1,5 °C (#25) | 46 (#7) |
| 1996-97 | 758 mm (#5) | 3,5 °C (#6) | 35 (#15, penúltima) |
| 1997-98 | Sin dato: falta un mes | Sin dato | Sin dato |
| 2015-16 | 371 mm (#34) | 3,6 °C (#5) | Sin dato |
| 2023-24 | Sin dato | **4,8 °C (#1)** | Sin dato |
| 2025-26 | 536 mm (#14) | 3,5 °C (#7) | **64 (#2)**, tras 1985-86 |

En La Molina, la correlación entre temperatura y días de nieve en las 15 temporadas con ambos datos completos es r = −0,34. Es débil por la muestra pequeña. El estudio de La Molina de 1956 a 1996 (Salvador Franch y otros, 2016) da r = −0,71 entre temperatura y nieve caída.

**Lectura de las temporadas de los años noventa:**
- **1995-96** fue muy buena y regular. Font-Romeu tuvo su segunda mejor temporada de su serie (1983-84 a 1996-97), y La Molina recibió la segunda mayor precipitación de su serie.
- **1996-97** tuvo dos caras.
  - A partir de unos 2.000 m fue buena: Canigou #5, Les Angles #5, Port d'Aula #8. El principio récord de noviembre a enero cargó la nieve.
  - A cotas medias fue pobre: L'Hospitalet #40/43, Beille #30/31, La Molina penúltima en días de nieve. El final seco y cálido la fundió.
- **1997-98, con Súper Niño, quedó entre la zona media y el fondo en todas las estaciones medidas.**
  - Fondo: L'Hospitalet tuvo la peor temporada de sus 43 (1961-62 a 2004-05); Formiguères, la #21 de 23.
  - Zona media: Les Angles #14 de 24, Port d'Aula #18 de 28, Beille #25 de 31.
  - Ninguna estación la tiene en su mitad alta.
- **2025-26 supera a 1996-97** en Canigou (150 frente a 128 cm). Allí solo 2008-09 fue mejor. «La mejor desde 1996» se sostiene en el Pirineo oriental.

## 5. Contexto de 2026-27

Las cifras de esta sección están en `reanalisis.json` (`contexto_actual`) y en `xema.json` (`arranque_actual`). Se generaron el 15-dic-2026.

- **El Niño es el más fuerte de la serie para septiembre a noviembre.** ONI:

| Año | 1982 | 1997 | 2015 | 2023 | **2026** |
|---|---|---|---|---|---|
| ONI sep-nov | +1,82 | +2,24 | +2,28 | +1,74 | **+2,73** |

  NAO de noviembre de 2026: +0,19.
- **Arranque muy seco.** Precipitación de ERA5 del 1-nov al 9-dic, comparada con la misma ventana de cada año (48 temporadas):

| Celda | 2026 | Mediana 1991-2020 | Puesto |
|---|---|---|---|
| Arcalís | 72 mm | 121 mm | #45 |
| Grandvalira | 56 mm | 93 mm | #42 |
| Font-Romeu | 50 mm | 99 mm | #44 |
| Masella | 52 mm | 78 mm | #30 |

- **Nieve medida por Meteocat**, media del 8 al 14 de diciembre:

| Estación | 2026 | Mediana 2009-2025 | Puesto |
|---|---|---|---|
| Bonaigua | 12 cm | 34 cm | #18 de 18, la peor |
| Lac Redon | 2 cm | 34 cm | #16 de 17 |
| Núria | 4 cm | 9 cm | #12 de 18 |
| Cadí Nord | 11 cm | 15 cm | #11 de 18 |

  Malniu y Ulldeter no tienen días suficientes en esa ventana: sin dato.
- **Tendencia de fondo.** El espesor medio de diciembre a abril de ERA5-Land en Arcalís fue de 66–71 cm por década entre los años ochenta y los 2010. En lo que va de los 2020 es de 51 cm. En Grandvalira pasa de 46–53 a 33 cm.

**Lectura de diagnóstico, no calibrada:**
- Los dos Súper Niños medidos (1997-98 y 2015-16) y el Niño fuerte de 2023-24 fueron temporadas pobres o mediocres.
  - 2015-16 y 2023-24 fueron muy cálidas.
  - 1997-98 fue más templada que cálida: puestos 12–15 de 47 en temperatura. Su déficit fue sobre todo de precipitación en el final de la temporada.
  - El calor es el factor que más se repite, pero no el único.
- Con el arranque seco, el análogo apunta a una temporada con nieve natural por debajo de lo normal, sobre todo a cotas medias.
- La muestra es de 3–5 casos y se mezcla con la tendencia al calentamiento. Un episodio de levante o un cambio de régimen, como en 1996-97 o 2017-18, puede cambiar el resultado. No hay base estadística para afirmar más.

## 6. Reproducir

```bash
python scripts/temporadas_nieve.py reanalisis   # Open-Meteo + NOAA CPC
python scripts/temporadas_nieve.py xema         # Meteocat, datos abiertos
python scripts/temporadas_nieve.py mf           # Météo-France, espejo público
# La Molina: GitHub Actions → «Temporadas · La Molina (AEMET)» (necesita el secreto AEMET_API_KEY);
# el artefacto aemet_la_molina.json se copia a docs/datos/temporadas/.
```

**Atribución:**
- Météo-France, Licence Ouverte 2.0.
- © AEMET (AEMET OpenData).
- Meteocat, datos abiertos de la Generalitat de Catalunya.
- ERA5 y ERA5-Land de Copernicus/ECMWF, servidos por Open-Meteo (licencia de Open-Meteo pendiente de verificar; ver `docs/NWP-CAPTURA.md`).
- NOAA CPC.
- La Molina de 1956 a 1996: Salvador Franch y otros, «Contribución al análisis nivométrico del Pirineo oriental: La Molina, periodo 1956-1996», X Congreso de la AEC, Alicante 2016, doi:10.14198/XCongresoAECAlicante2016-34.
