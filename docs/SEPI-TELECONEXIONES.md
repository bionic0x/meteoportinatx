# SEPI · Teleconexiones sobre el ranking de 58 inviernos (diagnóstico)

Paso 3 de los «Siguientes pasos» de `docs/SEPI.md`, dentro de las hipótesis H1 y H5 del protocolo congelado (`docs/SEPI-PROTOCOLO.md`, §6). Es un análisis **diagnóstico**: los índices son del mismo invierno y el protocolo prohíbe usarlos como predictores (§6 y §7, «fuga de información»). Nada de esto es un pronóstico estacional.

## 1. Plan fijado antes de calcular (7-12-2026)

Esta sección se escribió y se fusionó en el repositorio **antes** de ejecutar el análisis. Los resultados de la §2 no pueden cambiarla.

**Objetivo.** Medir cuánto se asocian los índices de teleconexión de CPC con el índice de invierno `I` de SEPI F03 v2 (`docs/datos/sepi-f03-v2/rankings_v2.csv`, variante principal) en los seis dominios, y si esa asociación cambia entre la vertiente oriental-mediterránea y la septentrional-atlántica (H1). Describir los inviernos de El Niño y La Niña (H5).

**Variables objetivo (12).** `I` en el estrato llano a 1.800 m y a 2.100 m de cada dominio: Couserans (control), Haute-Ariège, Orlu–St-Barthélemy, Andorra, Capcir–Puymorens y Cerdagne–Canigou. Las orientaciones N20 y NO20 no entran en las familias de pruebas.

**Índices (NOAA CPC, mismo invierno).**
- Familia H1 (sinóptica): media de diciembre a marzo de NAO, EA, EA/WR y SCA (`tele_index.nh`), y número de días con NAO diaria ≤ −1 de diciembre a marzo (`norm.daily.nao.cdas.z500`).
- Familia H5 (remota): ONI de diciembre a febrero (`oni.ascii.txt`).
- El invierno que empieza el año Y usa diciembre de Y y enero a marzo de Y+1; el ONI de DJF es la fila con año Y+1.

**Contraste de vertiente (familia H1-V).** Por invierno, `ΔEO` = media de `I` en los tres dominios orientales (Andorra, Capcir–Puymorens y Cerdagne–Canigou) menos la media en los tres septentrionales (Couserans, Haute-Ariège y Orlu–St-Barthélemy), llano a 1.800 m. Se prueba la asociación de `ΔEO` con los seis índices.

**Estadística.**
- Spearman ρ para cada par índice × objetivo.
- Intervalo del 95 % por bootstrap de bloques móviles (bloques de 3 inviernos, 5.000 réplicas, semilla 20261207).
- p bilateral por permutación de inviernos (10.000 permutaciones, misma semilla).
- Corrección FDR de Benjamini–Hochberg **por familia**: H1 (5 índices × 12 objetivos = 60 pruebas), H5 (12) y H1-V (6). Se considera asociación solo si q < 0,10.
- Se publican todas las pruebas, también las nulas.

**Composites ENSO (H5, descriptivo).** Para cada dominio, percentil medio de `I` (llano 1.800 m) en los inviernos con ONI DJF ≥ 1,0 (El Niño moderado o mayor), ≥ 1,5 (fuerte) y ≤ −1,0 (La Niña moderada o mayor), con intervalo bootstrap de los inviernos del grupo. Con tan pocos casos es una descripción, no una prueba.

**Sensibilidad fijada de antemano.** Repetir las correlaciones con 1985–86 a 2025–26, porque entre 1968 y 1984 la vertiente sur es sobre todo modelo (clase C del protocolo).

**Lo que este análisis no hace.** No predice el invierno 2026–27. No usa estos índices como predictores. No afirma causalidad. No mira otros estratos ni variantes para buscar una señal.
