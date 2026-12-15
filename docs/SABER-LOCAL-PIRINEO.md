# Saber local del Pirineo oriental: testimonios de observadores y eficiencia medida por rumbo

**Estado:** EXPERIMENTAL. Capa informativa del relieve fino. No modifica el realce orográfico, la cota efectiva, la cubeta fría ni ningún peso operacional. No es un aviso oficial.

## Qué es

`src/pirineo_saber_local.json` reúne dos tipos de conocimiento:

1. **Testimonios (saber local).** Lo que dicen observadores expertos sobre qué régimen de flujo hace nevar en cada zona.
   - Fuentes: Marco Lobera «Mostín» (ClimayNievePirineos, Nevasport, Tiempo.com), muse_matt (meteopirineu.com) y los foreros de Infoclimat, Nevasport e ICI Occitanie.
   - Hay 14 zonas, con los puntos del modelo de relieve que cubre cada una. La cara norte del Cadí (Cadí Nord) va aparte: no representa La Molina ni Masella.
   - Cada zona tiene una clase por rumbo: `muy_eficaz`, `eficaz`, `debil`, `nulo` o `foehn`.
   - Cada clase tiene al menos una fuente trazable, con autor, fecha y enlace. **Un testimonio sin fuente invalida la tabla entera.**
   - Un rumbo sin testimonio es UNKNOWN, no «nulo».
2. **Eficiencia medida** (bloque `empirico`, generado por `scripts/saber_local_eficiencia.py`):
   - **Qué se mide:** el aumento diario del espesor medio en las cuatro estaciones nivológicas de la XEMA que caen dentro del dominio del modelo, frente al rumbo a 700 hPa del radiosondeo de Barcelona.
   - **Periodo:** meses de noviembre a abril, de 2009 a 2026.
   - **Contraste con el modelo:** correlación de rangos (Spearman) con el forzamiento de Smith y Barstad (`p_oro_mmh`) del punto del modelo más cercano, promediado sobre los rumbos de 22,5° de cada sector, igual que la medida.

`src/pirineo_saber.py` hace la lectura. Para cada punto del relieve y el rumbo a 700 hPa de la hora actual, `pirineo.relieve_diag` publica en `orografia.puntos.<id>.saber_local`:
- la zona;
- el testimonio y los `id` de sus fuentes (el detalle de fuentes y reglas va una sola vez en `orografia.saber_local`);
- la eficiencia medida, si hay estación XEMA;
- la discrepancia con el modelo en ese rumbo;
- las reglas cualitativas aplicables.

## Método de la eficiencia

- **Variable 38 de la XEMA (espesor):** el conjunto abierto `nzvn-apee` la da en **mm hasta el 14-11-2021** y en cm después. El script divide entre 10 los valores anteriores al corte; es la misma regla que ya aplicaba `scripts/sepi/fetch_data.py`.
- **Días que cuentan:** solo los que tienen al menos 24 lecturas semihorarias. Un día sin dato no se cuenta, ni como nevada ni como día seco.
- **Nevada:** un aumento de 3 a 120 cm entre dos días seguidos.
- **Rumbo:** media vectorial del viento a 700 hPa de los sondeos de las 12 UTC del día anterior y de las 00 y 12 UTC del día. Hacen falta al menos dos sondeos.
- **Sectores:** diez, agrupando los 16 de 22,5°: NNE→N; NE y ENE→NE; ESE, SE y SSE→SE; SSW, SW y WSW→SW.
- **Eficiencia relativa:** cm por día del rumbo divididos entre los cm por día de la estación. 1,0 es la media de la estación.
- **Reproducción:** `python scripts/saber_local_eficiencia.py` necesita red. El JSON guarda el periodo y la huella `sha256_datos` de las entradas.

## Resultado

Periodo del 31-10-2009 al 11-12-2026. La última columna es la correlación con el forzamiento del modelo.

| Estación XEMA (punto del modelo, distancia) | W | WNW | NW | NNW | N | NE | E | SE | S | SW | ρ con el modelo |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Malniu, 2.229 m (Puigpedrós, 2,8 km) | 0,34 | 0,35 | 1,06 | 1,64 | 1,27 | 0,05 | 0,44 | 2,44 | 2,09 | 1,14 | 0,72 |
| Cadí Nord, 2.145 m (Comabona, 1,4 km) | 0,54 | 0,27 | 0,24 | 0,41 | 0,15 | 0,36 | 1,08 | 4,37 | 3,31 | 1,89 | 0,75 |
| Núria, 1.971 m (Núria, 0,2 km) | 0,34 | 0,25 | 0,70 | 0,77 | 0,85 | 0,46 | 1,40 | 2,78 | 2,92 | 1,65 | 0,68 |
| Ulldeter, 2.413 m (Gra de Fajol, 0,6 km) | 0,29 | 0,11 | 0,02 | 0,34 | 0,49 | 0,72 | 2,85 | 5,95 | 3,39 | 1,32 | 0,90 |

**Con el relieve de noviembre de 2026, el modelo ordenaba bien los rumbos** (ρ de 0,68 a 0,90). Tras la recalibración del 15-12-2026 (`docs/EXPERIMENTO-RECALIBRACION-RELIEVE.md`), el bloque `empirico` da 0,93 en Malniu, 0,85 en Cadí Nord, 0,89 en Núria y 0,95 en Ulldeter, y solo queda la discrepancia de Ulldeter con N. Antes discrepaba en cuatro rumbos de tres estaciones:

| Estación | Rumbo | El modelo | La estación | Lectura |
|---|---|---|---|---|
| Malniu | **NW** | Sin forzamiento (0,0) | 1,06 | Derrame sobre la divisoria, que el modelo lineal no recoge |
| Malniu | **E** | Realce (2,66) | 0,44 | El levante puro no carga la divisoria norte |
| Núria | **NE** | Realce (media del sector ≥ 2) | 0,46 | El retour d'est puro rinde poco en el Ripollès |
| Ulldeter | **N** | Realce (2,95) | 0,49 | El N apenas llega a Vallter, como dice Mostín |

Dos de las cuatro (Malniu E y Núria NE) apuntan a que **el modelo sobrevalora el E y el NE puros frente al SE**, coherente con `modelo-orografico-regimenes-y-cota`. Con dos casos no es una pauta establecida. La de Ulldeter con N es de otro tipo, y la de Malniu con NW apunta a la falta de derrame.

## Testimonios y contradicciones

- **Coinciden con los datos:**
  - el levante (SE) manda en Vallter, Núria y el Cadí;
  - el NW es débil en el Pirineo oriental de vertiente sur;
  - el W y el WNW son débiles en todas las estaciones.
- **No coinciden del todo** (están en `contradicciones`):
  - el SW, que el testimonio da como débil, queda por encima de la media en Núria (1,65), Ulldeter (1,32) y Cadí Nord (1,89), aunque muy por debajo del SE;
  - el N en el Ripollès no es nulo en Núria (0,85).
- **Contradicción abierta 1, el NW en Certascán.** Mostín (2008) dice que en Certascán y la Pleta del Prat el NW rinde «bastante poquito». Certascán no está en este dominio; el análisis exploratorio del proyecto (no versionado) daba NW (315°) y NNW tan eficaces como el N. Probablemente es una diferencia de definición de los sectores: los del foro no son el rumbo a 700 hPa.
- **Contradicción abierta 2, el N en el oriental.** Mostín dice que el norte se diluye al este del Puymorens. neige84 y muse_matt dicen que el NW y el N-NW nievan en el Capcir. En los datos, Malniu tiene el N y el NNW por encima de su media.
- **Contradicción abierta 3, el NW en Cadí Nord** (`nw_cadi_nord`). Bonsoms et al. (2021), citado por la auditoría de diciembre de 2026 y no consultado directamente, dice que los días de más de 15 cm en Cadí Nord los dominan flujos de NW. Con el viento a 700 hPa de Barcelona, los días con ≥15 cm de aumento de espesor caen en SW (26) y SE (21) y ninguno en NW. No se promedia: la causa (aumento de espesor frente a nieve nueva en 24 h, tipo sinóptico frente a viento local, desfase del sondeo, periodo) está sin comprobar.
- **Reglas cualitativas** (sin umbrales calibrados):
  - norte convencional frente a norte fuerte: necesita T500. La auditoría da un umbral orientativo de −30 a −34 °C con un número de Froude teórico sin calibrar, así que en operación sigue siendo UNKNOWN;
  - doble escalón con NW–N (`doble_escalon_oriental`): Ariège → Capcir → Cerdagne, con normales calculadas con Météo-France (abajo);
  - el viento barre la nieve tras los nortes;
  - la cota se desploma con SW en el Ara, el Cinca y el Ésera: es contexto fuera del dominio;
  - föhn en el Ariège con S o SW;
  - un levante extremo llega también al Pallars.

## Auditoría de diciembre de 2026: qué se ha comprobado

El usuario aportó un informe de auditoría del saber local. Es una fuente secundaria: lo que no se ha vuelto a calcular aquí sigue siendo SUPUESTO.

**Comprobado con Météo-France** (QUOT RR de los departamentos 09 y 66, años 1991–2020 con al menos 350 días válidos, calculado el 15-12-2026):

| Estación | Altitud | Años | Media anual | Informe |
|---|---|---|---|---|
| Ascou-Lavail (09023002) | 1090 m | 29 | 1261 mm | 1258,7–1259 ✓ |
| L'Hospitalet (09139001) | 1425 m | 26 | 1183 mm | 924–931 ✗ |
| Porté-Puymorens (66147001) | 1620 m | 22 (hasta 2012) | 823 mm | 885 (climatología comunal): no comparable, otra fuente y periodo |
| Formiguères (66082004) | 1495 m | 15 (2006–2020) | 738 mm | 737,3 ✓ |
| Mont-Louis (66117001) | 1600 m | 27 | 713 mm | — |
| Latour-de-Carol (66095001) | 1246 m | 25 | 616 mm | — |
| Sainte-Léocadie (66181001) | 1320 m | 26 | 557 mm | 559,1 ✓ |

El récord diario de Formiguères (83,0 mm el 22-01-2020, Gloria) también se confirma. La cifra de L'Hospitalet del informe no coincide con esta serie; puede ser otra estación o periodo.

**Integrado como contexto, sin verificar aquí:** la geometría del eje (WNW 13 %, NW 50 %, NNW 79 %, N 97 % de componente perpendicular), el Froude idealizado, las normales XEMA por inversión (Certascán ~1445 mm), las cifras de Bonsoms et al. y las de episodios. **Sin respaldo primario:** la «regla del 10 %» de Tavascán frente a Baqueira y las normales INM 1961–90 de Esterri y Tavascán.

## Informe de calibración de diciembre de 2026: qué se incorpora y qué no

El usuario aportó un segundo informe que propone recalibrar el modelo: recortar el peso del NE seco y del E zonal, separar el levante en cuatro subregímenes por el índice WeMOi y sustituir la divisoria «todo o nada» por un desbordamiento continuo con NW–N.

**No se aplica a los pesos**, por dos motivos:
- **Su modelo de partida no es este.** Corrige pesos de 0 a 1 por rumbo (NE 0,65, E 0,90) y una máscara binaria de la divisoria; aquí el relieve se calcula con Smith y Barstad sobre el DEM, con humedad por sector (antes de la recalibración, Cw del NE 0,0035 y del SE 0,007).
- **Sus métricas no son reproducibles:** no aporta datos, uno de los diez escenarios es sintético y ajusta 8 parámetros con 67 puntos.

**Contraste de su matriz con la eficiencia medida** (Spearman sobre 7 rumbos: WNW, NW, NNW, N, NE, E y SE):

| Estación | Matriz del informe | Modelo de noviembre de 2026 |
|---|---|---|
| Bonaigua | 0,95 | fuera del dominio |
| Certascán | 0,77 | sin punto del modelo |
| Espot | 0,25 | fuera del dominio |
| Cadí Nord | 0,32 | 0,63 |
| Ulldeter | 0,57 | 0,93 |

Las cifras de Bonaigua, Certascán y Espot salen del análisis exploratorio no versionado; las de Cadí Nord y Ulldeter, del bloque `empirico`. El fallo del informe está en la vertiente sur oriental (contradicción `matriz_calibracion_vertiente_sur`).

**Se incorpora como regla informativa:**
- `levante_subregimenes`: cuatro subregímenes del levante y el umbral WeMOi. El proyecto no calcula el WeMOi, así que el subrégimen queda UNKNOWN.
- `lluvia_sobre_nieve_levante`: con llevantada cálida la cota puede subir a 1800–2300 m y llover sobre la nieve.
- `permeabilidad_collados`: orden geométrico de los collados por los que cruza la nieve con NW–N.

## Límites

- **Distancia del sondeo:** Barcelona está a 150–250 km. En flujos del N el rumbo puede desviarse 20–30°.
- **El aumento de espesor no es nieve nueva.** El viento y el asentamiento lo infravaloran, sobre todo en crestas como Ulldeter.
- **Punto de contraste:** el punto del modelo es una cima cercana, no la estación. Malniu está a 2,8 km de Puigpedrós.
- **Muestra pequeña:** solo cuatro estaciones dentro del dominio. El Capcir, la Cerdagne, Andorra y el Ariège no tienen eficiencia medida aquí. Los datos de Météo-France y del SMA serían el siguiente paso.

## Lo que NO se ha hecho (requiere validación antes de tocar el motor)

- **No se han cambiado** la humedad por sector (`Cw`, `Hw`) ni los pesos del realce. Las discrepancias sugieren bajar el peso del E y el NE puros y añadir derrame con NW en la divisoria. Cualquier cambio necesita validación con espesor y precipitación medidos, y aprobación.
- **No se ha añadido la variable de aire frío en altura (T500)** para separar el norte convencional del fuerte.
- **La recalibración propia del relieve ya está aplicada** (Cw del NE ×0,1, Cw del E ×0,5, τf 2500 s con WNW–N), con su experimento y su contraste independiente en `docs/EXPERIMENTO-RECALIBRACION-RELIEVE.md`. Las cifras del informe de calibración del usuario no se trasladaron, porque su modelo es distinto.
- **Pendiente de lectura:**
  - los hilos de Nevasport 696889 y 1301375, y la página 1 del 1116127;
  - el hilo de los totalizadores de 2007 (según la auditoría, solo lista ubicaciones y altitudes, sin milímetros);
  - el foro de ClimayNievePirineos, que bloquea el acceso automático.
