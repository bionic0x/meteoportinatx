# SEPI F05 (PR #80, ya fusionado): revisión de código independiente

**Revisor:** perfil Ante/NEXUS `engineering-code-reviewer` (`/tmp/ante/engineering/engineering-code-reviewer.md`).
**SHA-256 del perfil:** `7509fcc3ea1dda46511b2801996305bf3d4a125576f9655ff0b63df25602f446` (**coincide** con el prefijo indicado, `7509fcc3ea1dda46`). OBSERVADO.
**Fecha:** 02-12-2026. **Alcance:** `scripts/sepi/f05_core.py`, `scripts/sepi/phase05_persistence.py`, `tests/test_sepi_f05_core.py` y `docs/datos/sepi-f05/` en `/home/claude/wt-sepi`. Referencias: protocolo congelado (`1ae92c1:docs/SEPI-P-PROTOCOLO.md`) y `docs/SEPI-F05-CONCRECIONES.md`.
**Modo:** solo lectura sobre el repositorio y `sepi-data`. Todas las ejecuciones se hicieron en `/tmp/sepi-cr/`, con enlaces a las entradas. Uso de git: `git show 1ae92c1:…` (según el encargo), un `diff` contra esa salida y un `git log --oneline -5`. Los tres son de solo lectura; no hubo ninguna otra operación de git.

## Resumen
- **Fugas temporales: no se encontró ninguna.** Hay tres pruebas de perturbación del futuro y en las tres, 0 celdas cambian en las predicciones emitidas antes del corte. También se revisó el código de cada punto de entrenamiento.
- **Reproducibilidad: es total.** La reejecución desde cero reproduce byte a byte `predictions`, `skill`, `primary_hypotheses`, `transition_matrix`, `log` y el manifiesto. Las 105 instantáneas coinciden con sus SHA-256.
- **UNKNOWN se respeta:** no se convierte en 0 en ningún punto.
- **Reservas:**
  - Desempate cronológico de los análogos a distancia 0, que sesga M0d en P1 hacia los inviernos más antiguos (CR-01).
  - Archivo de emisiones que puede quedar desincronizado sin aviso (CR-02).
  - Cuantiles publicados sin ponderar (CR-03).
- **Hipótesis primarias:** ninguna de las reservas afecta a H-P1–H-P3 (M0c-R frente a M0).

## Comandos ejecutados y resultados reales

| # | Comando | Resultado |
|---|---|---|
| 1 | `sha256sum /tmp/ante/engineering/engineering-code-reviewer.md` | `7509fcc3…f446` ✔ |
| 2 | `cd /home/claude/wt-sepi && python -m unittest tests.test_sepi_f05_core -v` | **13 pruebas, OK** (0,008 s) |
| 3 | `ruff check` de los tres ficheros | `All checks passed!` |
| 4 | Comprobación de `docs/datos/sepi-f05/emisiones_manifest.json` contra `sepi-data/f05/emisiones/*.json` | Hay 105 entradas y **0 discrepancias de SHA-256**. El manifiesto versionado es idéntico a `sepi-data/f05/emisiones/manifest.json` |
| 5 | Copias versionadas (`*.csv.gz` descomprimidos y `*.csv`) frente a `sepi-data/f05/*.csv` | Las 5 son idénticas |
| 6 | `SEPI_DATA=/tmp/sepi-cr/base python3 scripts/sepi/phase05_persistence.py` (entradas enlazadas; Python 3.13.18, pandas 3.0.5) | `69065 predicciones; 1580 filas de habilidad`, en 72 s. **Las 5 tablas y el manifiesto son idénticos byte a byte a los publicados** |
| 7 | `diff` entre el protocolo de `1ae92c1` y `wt-sepi/docs/SEPI-P-PROTOCOLO.md` | Solo cambian la línea de estado, la nota de k ∈ {3, 5, 7} y una fila del registro. El método no cambia |
| 8 | Recálculo independiente del CRPS, por la integral ∫(F−H)², en 600 predicciones al azar tomadas de las emisiones | Diferencia máxima de 0,0025, que se explica por el redondeo de los miembros a 4 decimales. La media difiere como máximo en 0,005 |
| 9 | Pruebas de fuga (sección siguiente) | 0 diferencias |
| 10 | Prueba de emisiones obsoletas (CR-02) | Se reproduce la desincronización |

El CI ejecuta estas pruebas: `src/nowcast.py:249` lanza `unittest discover -s tests` dentro de `selftest`. OBSERVADO en el código; no se ha comprobado en una ejecución del CI.

## Pruebas de fuga temporal realizadas

**Método** (scripts en `/tmp/sepi-cr/tools/perturb.py` y `compare.py`):
- Para un corte D, se sustituye por valores aleatorios no monótonos:
  - todo dato de S2M con fecha > D (SWE y HS);
  - todo objetivo de F04 cuyo periodo termine después de D: ΔSWE, G, L, G_HS, d30, d100 y fecha de formación.
- Después se reejecuta el pipeline completo y se comparan las columnas de predicción (`swe0`, `media`, `p10`, `p50`, `p90`, `n_miembros`, `frac_truncada`, `config`) de todas las predicciones con inicialización ≤ D.

| Corte D | Filas S2M / objetivos perturbados | Predicciones con inicio ≤ D | Celdas distintas | Control: predicciones posteriores que cambian |
|---|---|---|---|---|
| 2000-12-31 (inicio de P2-2000) | 851.490 / 1.848 | 19.120 | **0** | 49.497 de 49.945 |
| 2010-10-31 (inicio de P1-2010) | 528.300 / 1.152 | 38.240 | **0** | 30.402 de 30.825 |
| 2016-02-29 (inicio de P3-2015) | 353.070 / 744 | 49.350 | **0** | 19.236 de 19.715 |

**Prueba más exigente.** Las predicciones emitidas *exactamente* en el corte (P2-2000, P1-2010 y P3-2015) tienen su propio objetivo perturbado, y aun así no cambian. Esto descarta que se use el año evaluado:
- en la climatología (M0);
- en las tendencias (M0b);
- en las regresiones (M0c-R);
- en la normalización z-score;
- en la selección interna de k y de la ponderación;
- en los terciles del RPS;
- en la regla de degeneración.

OBSERVADO.

**Lectura del código** (OBSERVADO; confirma lo anterior):
- El entrenamiento es estrictamente anterior: `s < t` (`phase05_persistence.py:103`).
- La degeneración usa el P90 del entrenamiento (`:105`).
- Los terciles salen de `ty` (`:116`).
- En M0d, el z-score se calcula solo con el pool de entrenamiento, sin el invierno t−1 (`f05_core.py:156-161`).
- Los pliegues internos usan `seasons[:t]` (`f05_core.py:172-173`).
- En las matrices de transición, los límites solo usan `s < t` (`phase05_persistence.py:203-205`).
- SWE₀, HS₀ y el balance de 30 días se leen del día de inicialización o de días anteriores (`:93-95`). SWE₀ coincide exactamente con `swe0` de F04 (diferencia máxima 0).

**Límites de esta prueba:**
- No cubre la *naturaleza retrospectiva* de S2M. El valor de SWE₀ en la fecha de emisión procede de un reanálisis hecho años después. Eso es la definición de los modelos «R» (§5 del protocolo) y no una fuga del código; los modelos «O» siguen en UNKNOWN.
- La convención horaria del valor diario de S2M (`dat`) es UNKNOWN; ver CR-08.
- La agregación de la habilidad (bootstrap, Holm) usa todos los inviernos de prueba, como exige el diseño.

## Hallazgos

### CR-01 · P1 · Análogos: el desempate entre distancias iguales elige los inviernos más antiguos
- **Evidencia (OBSERVADO):**
  - `f05_core.py:126` ordena los vecinos con `d.sort(key=lambda t: t[0])`. Es una ordenación estable, así que los empates conservan el orden cronológico.
  - `:147`, `:181` y `:194` toman `nb[:k]`.
  - `_weights` (`:134-136`) reparte el peso solo entre los ceros que han quedado *dentro* de los k primeros.
- **Alcance medido:** en el ΔSWE de M0d-R hay más análogos a distancia 0 que k en estos pliegues:
  - P1: **170 de 210** pliegues (2.100 m llano) y **193 de 210** (1.800 m llano);
  - P2 a 1.800 m: 34 de 210;
  - P3 a 1.800 m: 13 de 210.
- **Ejemplo (macizo 74, 2.100 m, P1, invierno 2020):**
  - El estado es (HS₀, SWE₀) = (0, 0) y hay 44 inviernos con ese mismo estado.
  - La predicción usa 1968, 1969, 1970, 1971 y 1972 (k = 5, uniforme).
  - La media de esos 5 miembros es de 120 mm. La media de los 7 empatados más antiguos es de 135 mm, la de los 7 más recientes de 46 mm y la de todos los empatados de 73,7 mm.
- **Por qué importa:** con una tendencia de calentamiento (§8), el sesgo es sistemático y no aleatorio. También afecta a la selección interna de k, que puntúa con el mismo desempate.
- **Estado frente al protocolo:**
  - El protocolo no fija cómo desempatar más allá de k: su regla de «distancias exactamente iguales a 0» es ambigua sobre si se cuentan todos los exactos o solo los que entran en k.
  - No es una fuga, pero es una decisión de método tomada implícitamente en el código, y no figura ni en C1–C19 ni en el registro.
  - Solo afecta a M0d-R y M0d-R+, que son análisis secundarios. No afecta a H-P1–H-P3.
- **Recomendación:** que el titular decida una regla y la anote en el registro de cambios como **posterior a ver los resultados**. Opciones:
  - (a) incluir todos los empatados a la distancia del k-ésimo vecino, con pesos uniformes entre ellos;
  - (b) un desempate aleatorio con semilla fija.

  Después, añadir una prueba unitaria de empates más allá de k.
- **Esfuerzo:** S (código), M (reejecución, más la verificación y la nota en RESULTADOS).

### CR-02 · P1 · Archivo de emisiones: una reejecución deja instantáneas viejas y el manifiesto las firma sin aviso
- **Evidencia (OBSERVADO):** en `phase05_persistence.py:227-231` solo se escribe el JSON `if not os.path.exists(path)`. El manifiesto calcula el hash del fichero *existente*, mientras que `predictions.csv` y `skill.csv` se sobrescriben siempre (`:211-221`).
- **Reproducción:**
  - Se copiaron en `/tmp/sepi-cr/stale/f05/emisiones` las emisiones de una ejecución con entradas perturbadas y luego se ejecutó con las entradas reales.
  - Resultado: `predictions.csv` queda idéntico a la base, pero **31 de 105 entradas del manifiesto** firman instantáneas que no corresponden a él. Por ejemplo, en `P2_2020.json` la media es 254,404, frente a 252,115 en `predictions.csv`.
  - No hay ningún aviso ni error.
- **Estado de los datos publicados:** son **coherentes**. La reejecución limpia (#6) reproduce el mismo manifiesto, así que el defecto es latente y está en el proceso.
- **Recomendación:** si el fichero existe y su contenido difiere, abortar con un error explícito, o escribir cada ejecución en un subdirectorio propio (identificador de ejecución más el hash del código). Así se cumple la inmutabilidad de §4 sin desincronizarse.
- **Esfuerzo:** S.

### CR-03 · P2 · P10, P50 y P90 publicados sin ponderar en los análogos con ponderación inversa
- **Evidencia (OBSERVADO):** `phase05_persistence.py:125` y `:132-133` aplican `fc.quantile7` sobre `vals`, sin los pesos.
  - De 7.659 predicciones con ponderación inversa, en 1.343 la mediana ponderada difiere de la no ponderada (mismo criterio de cuantil).
  - En 725 la diferencia supera los 10 mm, y el máximo es de 312 mm.
- **Lo que no se ve afectado:** la media, el CRPS, el RPS, el MSSS, el MAE, el sesgo y Spearman sí usan los pesos (`:126-128`). Por tanto, **la habilidad no cambia**; solo son erróneas las columnas descriptivas de `predictions.csv`.
- **Recomendación:** usar un cuantil ponderado, o documentar en el README que son cuantiles de los miembros sin ponderar.
- **Esfuerzo:** S.

### CR-04 · P2 · El bootstrap se indexa por tamaño, no por inviernos (C13)
- **Evidencia (OBSERVADO):** en `phase05_persistence.py:154-155` se usa `boot[n] = fc.block_indices(n)` sobre la lista `common`, ya filtrada.
  - Con n = 35, los índices son los mismos para todos los dominios: correcto.
  - Con n < 35, los índices recaen sobre otros inviernos y la serie circular deja de ser cronológica.
- **Caso actual:** 4 filas de `skill.csv`, el d100 de Andorra (71) a 2.100 m en P3, con n = 23 por 12 degeneraciones.
- **Impacto:** secundario. Las 18 pruebas primarias tienen n = 35.
- **Recomendación:** generar los índices sobre los 35 inviernos y, para cada combinación, descartar los ausentes en cada réplica, o informar de la excepción.
- **Esfuerzo:** S.

### CR-05 · P2 · La referencia «1ae92c1» está escrita a mano y no se verifica contra el contenido
- **Evidencia (OBSERVADO):**
  - En `phase05_persistence.py:226` y `:233` el valor `"protocolo": "1ae92c1"` es un literal.
  - La puerta (`f04_core.py:145-147`) solo comprueba la marca «Estado: CONGELADO».
- **Situación actual:** el diff (#7) confirma que hoy el método es idéntico.
- **Riesgo:** una edición futura del protocolo seguiría firmándose como 1ae92c1.
- **Recomendación:** guardar en cada emisión y en el manifiesto el SHA-256 del protocolo leído y de `f05_core.py`/`phase05_persistence.py`.
- **Esfuerzo:** S.

### CR-06 · P2 · El orquestador no tiene pruebas, ni tampoco hay una prueba de regresión antifuga
- **Evidencia (OBSERVADO):** `tests/test_sepi_f05_core.py` solo prueba `f05_core`.
- **Sin cubrir:**
  - `INIT_DAY` (el 29 de febrero incluido);
  - `bounds` y `targets_for`;
  - `formation_ordinal` (61/62);
  - la ventana `s < t`;
  - las exclusiones y degeneraciones;
  - el paso de componentes a `classify`;
  - Holm sobre las 18 pruebas.
- **Pruebas existentes:** las 13 son correctas y verifican valores conocidos:
  - el CRPS de dos miembros;
  - Holm, comprobado a mano: [0,03, 0,06, 0,06] ✔;
  - el desempate en k = 7 con ponderación uniforme;
  - la exclusión de t−1.
- **Recomendación:** convertir la prueba de perturbación de este informe en una prueba sintética pequeña y extraer el bucle de `main()` a una función que se pueda probar.
- **Esfuerzo:** M.

### CR-07 · P2 · Retornos silenciosos sin registro
- **Evidencia (OBSERVADO):**
  - `phase05_persistence.py:111`: M0b vuelve a M0 sin dejar rastro en `cfg` ni en `log`. Con el año como predictor no ocurre nunca.
  - `:151-152`: la habilidad con n < 10 se omite sin registro. Hoy hay 0 casos: todas las combinaciones con predicciones tienen fila de habilidad.
  - `:213`: `write` falla si `rows` está vacío.
- **Impacto:** nulo en esta ejecución.
- **Recomendación:** registrarlo en `log.csv`.
- **Esfuerzo:** S.

### CR-08 · P2 · Entorno sin fijar y convención horaria de S2M (UNKNOWN)
- **Entorno:**
  - pandas no tiene versión fijada. La reproducción byte a byte se obtuvo con Python 3.13.18 y pandas 3.0.5 (OBSERVADO); el entorno de la ejecución original es UNKNOWN.
  - La estabilidad de `random.Random(seed).randrange` entre versiones de Python 3 es SUPUESTO; es estable desde la 3.2.
  - Recomendación: anotar las versiones en el manifiesto.
- **Convención horaria:**
  - A qué hora corresponde el valor diario `dat` de S2M (por ejemplo, 06 UTC del día o del día siguiente) es UNKNOWN. Si fuera del día siguiente, SWE₀ incluiría unas horas del periodo evaluado.
  - Es coherente con F04 (el mismo `swe0`), y en los modelos R está dentro del diseño, pero conviene documentarlo.
- **Esfuerzo:** S.

## Contratos y UNKNOWN (lo que está bien)
Todo lo de este apartado es OBSERVADO.
- **Objetivo o estado ausente:** se excluye y se registra (`phase05_persistence.py:97-102`); nunca se convierte en 0. En esta ejecución hay 0 exclusiones, porque S2M está completo (C19).
- **Degeneración:** no se emite predicción y se registra. Hay 47 casos, todos de d100 en Andorra a 2.100 m (P2: 35; P3: 12).
- **Censura de la formación:** se codifica como 62 y se acota a [1, 62] (C3, `:57-63`, `:71-72`).
- **Hipótesis primaria ausente:** entra en Holm con p = 1,0 y su estado es UNKNOWN (`:180`, `:185`), que es conservador.
- **JSON de las emisiones:** son estrictos, sin NaN ni Infinity (comprobado en los 105).
- **Unidades:** SWE en kg/m² (= mm) y HS en cm, como en §2. ΔSWE se trunca en −SWE₀, con SWE₀ del mismo estrato y día (C9).
- **Núcleo de cálculo:** el CRPS exacto ponderado (C10), el contraste centrado y la p de §7, el IC percentil (C15), la condición 3 sin Holm (C14), la semilla 20261128 con B = 2.000 y bloques de 5, el z-score con desviación muestral solo del entrenamiento y la exclusión de t−1 también en los pliegues internos coinciden con el protocolo y las concreciones.

## Lo no comprobado
- La corrección de `bimonthly_metrics.csv` (F04) como verdad de terreno. Se tomó como entrada; su reproducción está en otro informe.
- La adecuación estadística de los resultados y su interpretación en `docs/SEPI-F05-RESULTADOS.md`. Corresponde al informe estadístico.
- Que el CI haya ejecutado realmente estas pruebas en el PR #80: no se consultó el historial de ejecuciones.
- El efecto de CR-01 sobre la habilidad de M0d. No se reejecutó con otra regla de desempate, porque elegirla es una decisión del titular.
- La convención horaria de S2M (CR-08).

## Veredicto
**ACEPTA CON RESERVAS.**
- **Lo que se mantiene:**
  - El código no tiene fugas temporales demostrables: tres pruebas de perturbación, 0 diferencias.
  - Es reproducible byte a byte.
  - Respeta UNKNOWN.
  - Implementa fielmente el protocolo en lo que decide las hipótesis primarias.
- **Reservas que conviene resolver antes de citar resultados de M0d:**
  - **CR-01:** desempate cronológico, que sesga los análogos de P1.
  - **CR-02:** el archivo de emisiones puede desincronizarse sin aviso.

  Ambas son P1 y ninguna toca H-P1–H-P3.
- CR-03 a CR-08 son mejoras P2.
