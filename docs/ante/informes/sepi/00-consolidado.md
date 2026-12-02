# Verificación independiente SEPI (F03 v2, F04, F05 y GEO-01) · consolidado

**Ejecución:** 2-dic-2026, a petición del titular (tarea programada del Proyecto). Cuatro subagentes Ante, cada uno con su perfil de `bionic0x/Ante-agency-agents@9c54ba227875` verificado por SHA-256.

**Punto de partida:** los revisores no partieron de las conclusiones del proyecto, sino de:
- el **protocolo congelado `1ae92c1`**;
- `docs/SEPI-F05-CONCRECIONES.md`;
- los datos originales en `SEPI_DATA`.

**Modo de trabajo:** solo lectura. Las ejecuciones se hicieron en copias bajo `/tmp`. Los informes originales están en esta carpeta.

## Veredictos

| Revisión | Perfil | Veredicto | P0 | P1 |
|---|---|---|---|---|
| F05 inferencia y multiplicidad | academic-statistician | Acepta con reservas | 0 | 1 |
| F03 v2 y F04 reproducción | testing-reality-checker | Acepta con reservas | 0 | 1 |
| GEO-01 coherencia espacial | academic-geographer | Acepta con reservas | 0 | 8 |
| F05 código (fugas, contratos, reproducibilidad) | engineering-code-reviewer | Acepta con reservas | 0 | 2 |

## Lo que queda demostrado

- **F05 reproduce exactamente.** Las 18 hipótesis primarias se recalcularon desde el S2M bruto con código independiente: CRPSS, IC90, p, Holm por periodo y sobre 18, y los estados, todos idénticos.
- **Sin fugas temporales en F05.** Se alteraron todos los datos posteriores a tres cortes y las predicciones anteriores cambiaron en 0 celdas.
- **F05 se regenera byte a byte** desde cero, y los 105 SHA-256 de las emisiones coinciden.
- **F03 v2 y F04 reproducen byte a byte** (14 tablas). Una implementación independiente da diferencia 0 en métricas, puestos y clases A/B/C (348 filas) y en los objetivos de F04 (4.176 filas).
- **Verificador previo de F03 v2:** el que se quedó sin cuota se ha completado, con veredicto formal.

## Correcciones aplicadas en este PR

- **RC-01 (P1):** `SEPI-FASE03-COMPARATIVA.md:59` afirmaba que ninguna sensibilidad mueve los primeros puestos. Es falso (22 de 42 cambian). Corregido. El coordinador verificó la frase.

## Requiere decisión del titular (no aplicado)

1. **CR-01 (P1), desempate de análogos en M0d.** Lo confirmó el coordinador: `f05_core.py:126` ordena solo por distancia, de modo que en los empates entran los inviernos más antiguos. Ocurre en 170 de 210 pliegues a 2.100 m. Solo afecta a M0d, que es secundario; H-P1–H-P3 no cambian. Hay que elegir una regla (aleatoria con semilla, todos los empatados o el más reciente) y **registrarla como posterior a ver los resultados**.
2. **ST-01 (P1), alcance de los PASS-R.** Los dos PASS-R (Andorra P3 y Capcir P3) solo tienen habilidad en pérdidas (L_SWE), no en ganancias. El protocolo lo admite, pero el alcance declarado debe ser «pérdida o conservación de un manto existente». Hay que confirmar la redacción.
3. **GEO-01 (8 P1).**
   - **La comparación entre DEM no es independiente:** GLO-90 coincide con un submuestreo de GLO-30.
   - **El CPI nativo es inestable** porque usa D8 sin rellenar depresiones.
   - **D1 de GEO-01b da 0** en los seis pueblos, así que hay que redefinirlo antes de congelar GEO-01b.
   - **Puntos de referencia:**
     - Puigcerdà está en un promontorio, no en el fondo de la cubeta.
     - Falta el atributo de vertiente: Pas de la Casa y Envalira drenan al Ariège.
     - Hay coordenadas desplazadas 0,5–1 km.
     - Hay cotas erróneas, como Núria (2.180 frente a 1.968 m).
4. **CR-02 (P1), proceso de emisión.** Una emisión ya existente no se reescribe y el manifiesto la firma sin avisar. Los datos publicados hoy son coherentes, pero el proceso es frágil.

## P2 relevantes (backlog)

- **F03:**
  - RC-02: regla de clases A/B/C fijada en el mismo commit que los resultados; «sin ancla» se clasifica C y no UNKNOWN.
  - RC-07: falta la sensibilidad de cobertura al 80 % y 95 %.
- **F04:**
  - RC-03: el manifiesto apunta al hash del borrador v0.3.
  - RC-04: el documento F04 está desfasado.
- **Protocolo:** RC-08, la línea de estado de `1ae92c1` aún dice «no congelado».
- **F05:**
  - ST-03/04/07/08: redacción de p, análisis exploratorios y definición de REJECT.
  - CR-03: percentiles sin ponderar.
  - CR-04: bootstrap indexado por n.
  - CR-06: falta una prueba antifuga y pruebas del orquestador.
  - CR-08: versiones sin fijar.
- **GEO-01:** P2 varios (duplicados de estaciones, norte de cuadrícula, cita del factor de vista del cielo).

## Límites

Estas son revisiones de agentes de IA, no de especialistas humanos acreditados.
- No se ha comprobado la validez física de S2M ni la independencia de las anclas.
- En GEO-01 se revisaron 1 de 12 teselas y una sola ventana.
- Ninguna revisión concede autoridad para cambiar pesos operacionales ni activar aprendizaje adaptativo.
