# SEPI F05: verificación independiente de la inferencia y la multiplicidad

**Revisor:** perfil Ante/NEXUS `academic-statistician` (`/tmp/ante/academic/academic-statistician.md`, SHA-256 `4b023595c59becec2026cab38807f835e48e280885f9cd381bab7845cbf4280c`, comprobado con `sha256sum`; empieza por `4b023595c59becec`, como se pedía).
**Fecha:** 02-12-2026. **Modo:** solo lectura sobre `wt-sepi`, `meteoportinatx` y `sepi-data`. El código propio está en `/tmp/sepi-stat/`.
**Orden seguido:** primero el protocolo congelado, las concreciones, el código y los datos. `SEPI-F05-RESULTADOS.md` se leyó al final, solo para contrastar.

## 1. Fuentes y huellas

| Fuente | Huella (SHA-256, 16 primeros) |
|---|---|
| Protocolo `git show 1ae92c1:docs/SEPI-P-PROTOCOLO.md` (306 líneas) | `e67718d3c9f781ed` |
| `docs/SEPI-F05-CONCRECIONES.md` | `b3fabeae54accfea` |
| `scripts/sepi/f05_core.py` | `d1364bb6b4e4d2e5` |
| `scripts/sepi/phase05_persistence.py` | `7a4c4288206096b4` |
| Mi script `/tmp/sepi-stat/recalc.py` | `40884751fc9aa3bb` |

Python 3.13.18. S2M `s2m_ref_v2_69_74.csv.gz`: fechas del 19680101 al 20261126.

## 2. Comandos y resultados reales

1. **Coincidencia entre lo versionado y los datos originales.** Comparé con `cmp` (y `zcat … | cmp -` para los `.gz`) `skill.csv`, `primary_hypotheses.csv`, `transition_matrix.csv`, `predictions.csv`, `log.csv` y `emisiones/manifest.json` de `sepi-data/f05` con `wt-sepi/docs/datos/sepi-f05/`. **Los seis son idénticos byte a byte.**
2. **Coherencia interna:** `primary_hypotheses.csv` coincide con las filas `M0c-R / 2100 / llano / dswe` de `skill.csv` en CRPSS, p e `ic90_sup` (diferencia < 1e-9).
3. **Recálculo independiente desde S2M bruto** (`python3 -I /tmp/sepi-stat/recalc.py`). No uso `bimonthly_metrics.csv` ni el código de F05. Hago lo siguiente:
   - ΔSWE, G_SWE y L_SWE a partir de `equivalent_eau` diario (2.100 m, `exposition = −1`, `pente = 0`);
   - SWE₀ el 31-oct, el 31-dic y el último día de febrero;
   - M0 y M0c-R por MCO con residuos, más el truncado en −SWE₀ (en G y L, en 0);
   - el CRPS exacto;
   - origen móvil 1968 → 1991–2025;
   - el bootstrap, Holm y la clasificación, con implementación propia en numpy.
   - **CRPS por invierno:** la diferencia máxima con `predictions.csv` es **5,0e-06** en 630 pares (M0 y M0c-R, ΔSWE, 6 dominios × 3 periodos × 35 inviernos). Se explica por el redondeo a 5 decimales del CSV.
   - **Bootstrap A:** replica el algoritmo declarado: `random.Random(20261128)`, bloques circulares de 5, ⌈35/5⌉ = 7 bloques, B = 2.000. Reproduce **exactamente** p, CRPSS, IC90, Holm(6), Holm(18) y el estado de las 18 hipótesis.
   - **Bootstrap B:** generador independiente (numpy PCG64, semilla 12345), con el mismo diseño. Sirve para medir la sensibilidad Monte Carlo. **Ningún estado cambia.**
4. **Sensibilidad a la longitud de bloque**, fuera del protocolo e informativa, solo en P3, con los CRPS de `predictions.csv`: bloques 1, 3, 5, 8 y 10. Autocorrelación de primer orden de D_t en P3: Andorra 0,093; Capcir 0,041; Cerdagne −0,049.

## 3. Tabla de recálculo: mi valor frente al versionado

Mi valor sale del bootstrap A; entre corchetes, el del bootstrap B. «=» significa idéntico al versionado con 5 decimales.

| H | Dominio | CRPSS mío / vers. | IC90 mío (A) [B] | p mío (A) [B] / vers. | p Holm(6) mío (A) [B] / vers. | Estable 2002 | G o L | Estado mío / vers. |
|---|---|---|---|---|---|---|---|---|
| P1 | 69 Couserans | 0,00940 = | −0,02006 … 0,03558 = [−0,0163 … 0,0376] | 0,27836 = [0,292] | 1 = [1] | no | no | REJECT = |
| P1 | 70 Haute-Ariège | 0,01227 = | −0,02150 … 0,04499 = [… 0,0456] | 0,27786 = [0,289] | 1 = | no | no | REJECT = |
| P1 | 71 Andorra | −0,03462 = | −0,09715 … 0,01092 = | 0,86257 = | 1 = | no | no | REJECT = |
| P1 | 72 Orlu | 0,00455 = | −0,01283 … 0,02078 = | 0,32984 = | 1 = | no | no | REJECT = |
| P1 | 73 Capcir | 0,01010 = | −0,01606 … 0,03400 = | 0,24938 = | 1 = | no | no | REJECT = |
| P1 | 74 Cerdagne | −0,00430 = | −0,02061 … 0,00542 = | 0,72864 = | 1 = | no | no | REJECT = |
| P2 | 69 | −0,03890 = | −0,09595 … 0,00782 = | 0,87856 = | 1 = | sí | no | REJECT = |
| P2 | 70 | −0,05245 = | −0,09581 … −0,02411 = | 0,98751 = | 1 = | sí | no | REJECT = |
| P2 | 71 | −0,00415 = | −0,00765 … −0,00064 = | 0,94753 = | 1 = | sí | sí (L) | REJECT = |
| P2 | 72 | −0,01306 = | −0,03944 … 0,00891 = | 0,81659 = | 1 = | no | no | REJECT = |
| P2 | 73 | −0,00861 = | −0,01928 … −0,00029 = | 0,91904 = | 1 = | sí | no | REJECT = |
| P2 | 74 | 0,00365 = | −0,04022 … 0,05657 = [… 0,0529] | 0,45677 = [0,414] | 1 = | no | no | UNKNOWN = |
| P3 | 69 | −0,00763 = | −0,02514 … 0,00705 = | 0,79660 = | 1 = | sí | no | REJECT = |
| P3 | 70 | −0,03046 = | −0,06978 … 0,00179 = [… 0,00323] | 0,92504 = | 1 = | sí | no | REJECT = |
| P3 | **71 Andorra** | **0,35535 =** | 0,25102 … 0,41613 = [0,2537 … 0,4170] | **0,00050 =** [0,0005] | **0,00300 =** [0,003] | sí (17,5 / 13,5) | sí (L) | **PASS-R =** |
| P3 | 72 | −0,01554 = | −0,03043 … −0,00219 = | 0,96052 = | 1 = | sí | no | REJECT = |
| P3 | **73 Capcir** | **0,25575 =** | 0,18256 … 0,31625 = [0,1837 … 0,3156] | **0,00050 =** [0,0005] | **0,00300 =** [0,003] | sí (10,7 / 17,8) | sí (L) | **PASS-R =** |
| P3 | **74 Cerdagne** | **0,14373 =** | 0,00801 … 0,23483 = [0,0278 … 0,2342] | **0,03098 =** [0,02499] | **0,12394 =** [0,09995] | sí (17,6 / 8,8) | sí (L) | **UNKNOWN =** |

Holm sobre las 18 pruebas, mío (A) frente al versionado: Andorra P3 0,009 = 0,009; Capcir P3 0,009 = 0,009; Cerdagne P3 0,49575 = 0,49575; el resto, 1 = 1. Con el bootstrap B: 0,009, 0,009 y 0,3998.

**Componentes del criterio 3 en P3, recalculados.** L_SWE: p = 0,0005 en Andorra, Capcir y Cerdagne, con CRPSS de 0,230, 0,275 y 0,272, que coinciden con `skill.csv`. G_SWE no cumple en ningún dominio: CRPSS de −0,036 a 0,0006.

## 4. Comprobaciones pedidas

| Aspecto | Protocolo (§6–§7) y concreciones | Implementación | Veredicto |
|---|---|---|---|
| Tipo de bootstrap | Circular por bloques sobre los inviernos de prueba; nula con las D centradas; IC percentil no centrado que no decide (§6 l.183; §7 l.200–204) | `block_indices` (f05_core.py:199–210), `paired_test` (213–229): D − D̄ centradas, p = (1 + #{D̄* ≥ D̄}) / (B + 1), IC con cuantiles 0,05 y 0,95 del CRPSS remuestreado | Conforme. OBSERVADO |
| Bloque, réplicas y semilla | 5, 2.000, 20261128 (l.183, l.295; C13) | f05_core.py:12–14 | Conforme. OBSERVADO |
| Mismos inviernos para todos los dominios | §6 l.183; C13 | `boot[n]` compartido por n (phase05:154–155). En las 18 primarias n = 35 en todos los casos, así que los índices son los mismos | Conforme en las primarias. OBSERVADO (ver ST-05) |
| Autocorrelación | Bloque de 5 fijado por el protocolo | Autocorrelación de primer orden de D en P3: ≤ 0,09 | El bloque de 5 es prudente. OBSERVADO |
| Familia de Holm | 6 p-valores por periodo, α = 0,05 (l.197, l.203); 18 para afirmaciones sobre la temporada (l.222) | phase05:178–181 (familia = M0c-R, ΔSWE, 2.100 llano, 6 dominios, un periodo); 191–193 (18) | Conforme. Holm escalonado y monótono, correcto (f05_core.py:232–241). Un dominio sin datos recibiría p = 1, que es conservador |
| Criterio de PASS-R | (1) p Holm < 0,05 y CRPSS > 0; (2) mismo signo de D̄ en 1991–2001 y 2002–2025; (3) G o L con el mismo contraste (C14: p < 0,05 sin Holm y CRPSS > 0) | `classify` (f05_core.py:244–256); `estable` (phase05:163–173, PRE2002 = 1991–2001); `comp` (183–184) | Conforme. OBSERVADO |
| REJECT | Cota superior del IC90 del CRPSS < 0,05 (l.217; C15) | f05_core.py:252–253 | Conforme. OBSERVADO |
| Hipótesis primarias | H-P1 a H-P3: M0c-R frente a M0, ΔSWE, 2.100 m en llano, 6 dominios, inicialización inmediatamente anterior (l.116, l.197) | `primary_hypotheses.csv`: exactamente esas 18 filas; SWE₀ del 31-oct, 31-dic y último día de febrero (phase05:44–45; C1) | **Coinciden con las prerregistradas.** OBSERVADO |
| Origen móvil | Entrenamiento inicial 1968–1990 (23 inviernos) y prueba 1991–2025 (35) | phase05:36–37 y 103; n = 35 en las 18 | Conforme. OBSERVADO |

## 5. Hallazgos

| ID | Sev. | Hallazgo | Evidencia | Tipo | Recomendación | Esfuerzo |
|---|---|---|---|---|---|---|
| ST-01 | P1 | **El PASS-R de P3 (Andorra y Capcir) se apoya en el criterio 3 solo a través de L_SWE.** G_SWE no tiene habilidad: CRPSS ≤ 0,0006. El protocolo lo admite («G **o** L», l.209) y lo señala como confusión aritmética (§8, l.229). Es un PASS-R formalmente válido, pero el criterio 3 no lo protege de verdad frente a la dependencia entre SWE₀ y las pérdidas. | skill.csv, filas 193, 197, 337 y 341; mi recálculo | OBSERVADO; la interpretación física es SUPUESTO | Mantener PASS-R con la «lectura obligatoria» que ya figura en RESULTADOS (l.68–70). No presentarlo como predictibilidad del balance más allá de «pérdida o conservación de un manto existente». Para v0.5, valorar un criterio 3 que exija G, o un control con ΔSWE relativo a SWE₀, prerregistrado | S |
| ST-02 | P2 | **H-P3 Cerdagne (UNKNOWN) es frágil frente al Monte Carlo y a la longitud de bloque.** p Holm(6) = 0,124 (A) y 0,100 (B). Con bloque 8 o 10 (fuera del protocolo) baja a 0,046 y 0,036. La decisión de protocolo (bloque 5) es UNKNOWN con ambos generadores. | Sensibilidad (§2.4) | OBSERVADO | Mantener UNKNOWN, que es lo correcto según el protocolo. No reinterpretarlo como «casi PASS-R» ni cambiar el bloque después de ver los datos. Si se quiere, declarar la sensibilidad como exploratoria | S |
| ST-03 | P2 | **El p mínimo resoluble es 1/2.001 = 0,0005**, y RESULTADOS lo redondea a «0,001» (l.43 y 45). No cambia nada, porque Holm 0,003 y 0,009 sigue muy por debajo de 0,05, pero el p real es una cota, no un valor. | primary_hypotheses.csv (p = 0,0005); RESULTADOS l.43, l.45 | OBSERVADO | Escribir «p ≤ 0,0005 (mínimo con B = 2.000)» | S |
| ST-04 | P2 | **Afirmaciones secundarias redactadas como hallazgos.** «Sí en la conservación» (P2, d30 y d100 con p < 0,05 sin corrección), «Conservación: sí» en P3 y «M0b supera claramente a M0» se apoyan en p sin ajustar dentro de un conjunto de unas 395 comparaciones por modelo. El protocolo (l.224) las limita a descriptivas, sin afirmaciones de habilidad confirmada. | RESULTADOS l.57–59, l.66, l.78; skill.csv | OBSERVADO | Etiquetar cada una como «exploratorio, p sin corregir por multiplicidad» y quitar el «sí» categórico | S |
| ST-05 | P2 | **Los índices del bootstrap se indexan por n y por posición, no por invierno.** Si una serie tiene exclusiones (d100 de Andorra en P3, n = 23), sus índices no corresponden a los mismos inviernos que las demás. No afecta a las primarias, que tienen n = 35 en todos los casos. | phase05:154–155; skill.csv (4 filas con n = 23) | OBSERVADO | Remuestrear posiciones de la lista completa de inviernos de prueba y filtrar después, o documentar la limitación | S |
| ST-06 | P2 | **Precedencia latente entre PASS-R y REJECT.** Un caso con 0 < CRPSS y cota superior del IC90 < 0,05, significativo tras Holm, cumpliría las dos condiciones. `classify` da prioridad a PASS-R, y el protocolo no lo resuelve. No ocurre en F05. | f05_core.py:248–253 | OBSERVADO (no ocurre); el impacto futuro es SUPUESTO | Anotar la regla de precedencia en el registro de concreciones como posterior a la ejecución, sin efecto en F05 | S |
| ST-07 | P2 | **El REJECT no tiene control de multiplicidad.** Son 15 de 18 decisiones REJECT con IC90 marginales, sin ajustar. El protocolo lo define así; es correcto según el protocolo, pero con 18 IC al 90 % cabe esperar algún REJECT espurio. Además, REJECT significa «sin mejora ≥ 0,05», no «sin habilidad». En P1, 69, 70, 72 y 73 tienen CRPSS > 0. | primary_hypotheses.csv | OBSERVADO | En RESULTADOS, definir REJECT como «se descarta una mejora útil (≥ 0,05)», no como «no hay habilidad» | S |
| ST-08 | P2 | RESULTADOS l.53 dice «REJECT … como se declaró de antemano». El protocolo (l.117) declaró que M0c tendría **poca información**, no un REJECT. | proto l.117; RESULTADOS l.53 | OBSERVADO | Reformular: «coherente con la expectativa declarada» | S |

No encuentro ningún P0: no hay errores de cálculo ni desviaciones del protocolo en la inferencia primaria.

## 6. Lo no comprobado (UNKNOWN)

- La exactitud de los **análogos M0d** (selección interna, empates, exclusión del invierno anterior) y de **M0b**: no los recalculé. Son secundarios.
- Las **matrices de transición** y las cifras «13 de 13 / 12 de 13 / 8 de 9» de RESULTADOS l.72.
- Las métricas secundarias (MSSS, RPSS, Spearman, MAE y sesgo) y los porcentajes de truncado (14–29 %).
- La integridad de las 105 emisiones JSON frente al manifiesto: solo comparé el manifiesto entre las dos ubicaciones, no los SHA de cada JSON.
- La calidad de S2M como verdad, y la ruptura de SAFRAN en 2002 como confusión física. Está fuera de este encargo.
- No ejecuté `phase05_persistence.py`. Mi recálculo es una reimplementación propia desde el S2M bruto, lo que constituye una comprobación más independiente que volver a ejecutarlo.

## 7. Veredicto

**ACEPTA CON RESERVAS** frente al protocolo congelado `1ae92c1` y las concreciones C1–C19.

- **La inferencia primaria se reproduce exactamente** desde los datos brutos: las 18 hipótesis, los CRPSS, los IC90, los p, Holm por periodo y sobre 18, y los estados.
- Bootstrap, Holm, PASS-R y REJECT se implementan como dice el protocolo, y las hipótesis primarias coinciden con las prerregistradas.
- Los dos PASS-R (Andorra P3 y Capcir P3) son robustos al generador aleatorio y a la longitud de bloque, con p en el mínimo resoluble.
- **Reservas:** ST-01 (el criterio 3 se cumple solo por L_SWE, la confusión aritmética que declara §8, así que el alcance del PASS-R debe quedar acotado), ST-02 (Cerdagne P3 es frágil, sin que cambie su UNKNOWN) y ST-03/04/07/08 (redacción de RESULTADOS en las afirmaciones secundarias y en los p).
