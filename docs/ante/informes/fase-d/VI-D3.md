# Informe VI-D3 · Ingeniería hidráulica: bombeo, caudales y presión

**Revisor:** especialista independiente (solo lectura) · **Fecha:** 2026-12-02
**Checkout revisado:** `/home/claude/wt-ante` en `main` 6c473aa (sin cambios locales: `git status` vacío antes y después)
**Toolkit:** `/tmp/ante` en `9c54ba227875633068e4eee919770b324b745d9c`, que coincide con el declarado en el paquete

> Este informe lo escribe un especialista. **No** es el informe consolidado del verificador (`testing-reality-checker`), que el paquete exige aparte y que no he redactado.

---

## 1. Perfiles, hashes y hueco declarado

| Perfil | Ruta | SHA-256 medido | Esperado (16) | ¿Coincide? |
|---|---|---|---|---|
| `specialized-civil-engineer` | `/tmp/ante/specialized/specialized-civil-engineer.md` | `37c9c37511345799235dcb41a4bd92c5577614c392b9a1fa3a1afee112e5de3b` | `37c9c37511345799` | sí |
| `academic-statistician` | `/tmp/ante/academic/academic-statistician.md` | `4b023595c59becec2026cab38807f835e48e280885f9cd381bab7845cbf4280c` | `4b023595c59becec` | sí |

**Hueco declarado.** El toolkit **no tiene un perfil de ingeniería hidráulica de innivación** (bombeo, redes a presión, cañones de nieve). He buscado en los nombres de archivo `hidra|hydra|snow|innov|pump|water|mechan`: solo aparece `healthcare-innovation-strategist.md`, que no tiene relación con esto. Uso el perfil más próximo, `specialized-civil-engineer`, que en realidad se centra en estructuras y geotecnia, no en hidráulica. De él tomo el método: declarar las bases de cálculo, las hipótesis y las combinaciones, y comprobar los estados límite. Lo completo con el marco de `academic-statistician`, que interroga cada cifra (medida, comparación, supuestos, incertidumbre). Un perfil escrito no es una capacidad medida: este informe es una revisión aritmética y de coherencia, no una validación de ingeniería hidráulica.

Hashes de las evidencias (coinciden con el prefijo del paquete): `scripts/geo05_simulador.py` ff27b51ac5c4e9de…, `tests/test_geo05_simulador.py` 62e3c79974cd43a7…, `fichas-fabricantes.csv` 90d10816a14229a8…, `agregados-20261130.csv` 2945e2c0e322a668…, `lab/v07/datos/simulacion.json` 25b6c18c9489c3e1….

## 2. Comandos ejecutados y resultado real

```bash
cd /home/claude/wt-ante && python -m unittest tests.test_geo05_simulador -v
# Ran 6 tests in 0.001s — OK (6/6)
python scripts/geo05_simulador.py --out /tmp/sim-revision.json
# Se ejecuta sin error. Diferencias con lab/v07/datos/simulacion.json: solo la clave "fuente_meteo" (ruta de entrada).
# Todos los escenarios y estaciones son idénticos → resultado REPRODUCIBLE (OBSERVADO).
```

**Recálculo a mano (script propio fuera del checkout, sin usar `simular`)** de Grandvalira, escenario central, ámbito `muestra_osm`. Paso a paso:

1. Desplazamiento por temperatura del agua = 0,25·(2,5−1) = 0,375 °C. Umbral de arranque efectivo = −2,875 °C; plena producción a −6,375 °C.
2. Caudal por cañón y hora = f(Tw)·5 l/s·3,6, con f = 0 si el viento supera 12 m/s. Sumando 573 cañones × 96 h: **agua = 43 053,2 m³**. El simulador da 43 053. OBSERVADO.
3. Cañón-horas con caudal > 0: **7 822**. Energía de máquina = 7 822 × 22 kW = 172 084 kWh. Energía de bombeo = 43 053,2 × 0,7 = 30 137 kWh. **Total = 202,22 MWh**. El simulador da 202,2. OBSERVADO.
4. Masa = 43 053 × 0,75 = 32 290 t y volumen = 32 290 000 / 400 = 80 725 m³. Ambos coinciden. OBSERVADO.
5. Caudal horario máximo de la muestra: 5 187,7 m³/h, por debajo del techo de 6 250 m³/h. Eso explica `horas_limitadas_hidraulica = 0`. OBSERVADO.

**Comprobación adicional.** Masella, escenario favorable, flota: factor 587/51 = 11,51. Agua 305,28 × 11,51 = 3 513,7 m³ y energía (91 × 11,51 × 22 + 3 513,7 × 0,5)/1000 = **24,8 MWh**. Coinciden con el JSON. OBSERVADO.

**Unidades** (OBSERVADO en `geo05_simulador.py`):
- l/s → m³/h con ×3,6 (línea 102): correcto.
- La suma de m³/h con paso horario da m³: correcto, porque `tiempos` es horario y consecutivo (96 pasos).
- kWh/1000 → MWh (línea 206): correcto.
- t → m³ de equivalente en agua con ρw = 1000 kg/m³: correcto.
- m³ de nieve = t·1000/ρ (línea 201): correcto.

## 3. Hallazgos

### D3-01 · P1 · Los caudales nominales supuestos (5 y 8 l/s) superan el caudal medio que implica el único dato hidráulico de clase A, y el motivo no lo contrasta
- **Evidencia:** `agregados-20261130.csv` da para Grandvalira un caudal simultáneo de 6 250 m³/h con 795 cañones simultáneos, ambos `A_operador_prensa`. Eso equivale a 6 250/795 = 7,86 m³/h = **2,18 l/s de media por cañón** con todos en marcha. `geo05_simulador.py:44-54` usa `q_nom_ls` = 3 / 5 / 8. El motivo de la línea 57 solo lo compara con el máximo DEMACLENKO de 12 l/s.
- **Estado:** el cociente de 2,18 l/s es OBSERVADO (aritmética sobre datos A). Que todos los cañones simultáneos funcionen al mismo caudal es SUPUESTO: puede haber reparto desigual por escalones.
- **Consecuencia:** en el escenario central el techo nunca actúa (máximo de 5 188 m³/h) porque f(Tw) medio ≈ 0,31. Sin embargo, con f = 1 la muestra pediría 573 × 18 = 10 314 m³/h. El escenario favorable llega a 14 465 m³/h y queda limitado 10 h. La cota de 12 l/s es un máximo de máquina; el dato de 2,18 l/s es la mejor referencia de red que existe.
- **Recomendación:** citar en `MOTIVOS["q_nom_ls"]` el caudal medio implícito de 2,18 l/s y explicar por qué el central lo supera, o bajar el central. Añadir una prueba que compruebe la coherencia q_nom·N_simultáneos frente al techo.
- **Esfuerzo:** S.

### D3-02 · P1 · Se aplica el techo de todo el dominio (6 250 m³/h) a una muestra parcial (573 cañones), así que el techo queda demasiado holgado
- **Evidencia:** `geo05_simulador.py:188,195`. En el ámbito `muestra_osm` el techo se aplica sin prorratear. La muestra tiene 573 cañones OSM. El dominio declara 795 simultáneos (clase A) y unos 1 150 en total (clase C, no verificado).
- **Estado:** OBSERVADO en el código. El efecto en la cifra es UNKNOWN, porque no hay inventario total de clase A.
- **Consecuencia:** en el escenario favorable la muestra recibe el 100 % de un caudal que en la realidad comparte con cañones no cartografiados. Los 142 065 m³ del favorable en Grandvalira pueden estar sobreestimados respecto a lo que la red entrega a esos 573. En el central no influye.
- **Recomendación:** en `muestra_osm`, o prorratear el techo (por ejemplo 573/795 como cota, marcado SUPUESTO), o etiquetar el resultado como «techo de dominio aplicado a muestra parcial: cota superior».
- **Esfuerzo:** S.

### D3-03 · P1 · Escalado muestra→flota en Masella: el SUPUESTO de representatividad está marcado pero no se ha contrastado, y la cobertura en altitud muestra que la muestra es incompleta
- **Evidencia:**
  - La muestra Masella son 51 cañones de 587 (8,7 %), sin selección aleatoria: es lo que OSM tiene cartografiado. Su cota va de 1 739 m a 2 263 m (mediana 1 922 m), medida en `lab/v07/datos/innivacion.json`.
  - El dominio declarado cubre 1 600–2 535 m (`agregados-20261130.csv`, clase A). La muestra no cubre ni la franja superior de 2 263 a 2 535 m (la más fría) ni la inferior de 1 600 a 1 739 m.
  - El factor 11,51 se aplica de forma uniforme (`geo05_simulador.py:190,194`).
- **Estado:** la cobertura es OBSERVADO. El signo del sesgo es SUPUESTO: probablemente se infraestima la producción en noches marginales, porque en la franja alta la Tw es más baja.
- **Positivo:** el criterio «flota solo con cifra clase A» se cumple (OBSERVADO, líneas 158 y 164-165). Grandvalira no se escala con los 795 *simultáneos* ni con los ~1 150 de clase C, y queda `flota_declarada: UNKNOWN`. Correcto.
- **Recomendación:** publicar junto a `flota_declarada` la cobertura en altitud de la muestra frente al desnivel oficial. Valorar un escalado estratificado por bandas de altitud (SUPUESTO explícito) o, como mínimo, una advertencia de sesgo.
- **Esfuerzo:** M.

### D3-04 · P2 · La energía de máquina domina (85 % del total) y se factura a 22 kW completos aunque el cañón trabaje a caudal parcial o esté limitado por el techo
- **Evidencia:**
  - Grandvalira central: máquina 172,1 MWh frente a bombeo 30,1 MWh (recálculo de §2). El caudal medio cuando hay marcha es 43 053/(7 822·18) = 0,31 del nominal.
  - `horas_marcha` cuenta cualquier hora con caudal > 0 (línea 198) y se calcula antes del techo: en el favorable de Grandvalira hay 10 h limitadas y la energía de máquina no baja.
  - Además, 22 kW procede de TechnoAlpin TR10/TT10 de ventilador y no incluye la calefacción de 1,3 kW. Las 573 entidades OSM no indican si son de ventilador o lanza (`agregados`: «573 sin etiqueta fan/lance»).
- **Estado:** OBSERVADO en código y cifras. Que un ventilador consuma casi lo mismo con cualquier caudal es SUPUESTO plausible, pero no está escrito en `MOTIVOS`.
- **Recomendación:** documentar en `MOTIVOS["kw_maquina"]` la regla de potencia constante con caudal parcial y su motivo. Decidir y documentar qué ocurre con las horas de máquina cuando actúa el techo. Mostrar una banda de energía con lanzas (UNKNOWN de potencia, pero de signo conocido).
- **Esfuerzo:** S.

### D3-05 · P2 · El bombeo de 0,5–1,0 kWh/m³ no tiene una justificación física explícita y es bajo frente a la presión de servicio de las fichas
- **Evidencia:** fórmula física E[kWh/m³] = p[bar]/(36·η). Las fichas de clase B dan una presión de servicio de 8 ÷ 40 bar (TR10/TT10) y de 8–50 bar (Titan 4.0) en `fichas-fabricantes.csv`. Con η de bomba = 0,75 (SUPUESTO mío, solo para el contraste), 0,5 / 0,7 / 1,0 kWh/m³ equivalen a una altura total de **13,5 / 18,9 / 27 bar**, sin contar elevación ni pérdidas de red. Con 40 bar en boquilla y η = 0,75 saldrían ≈ 1,48 kWh/m³.
- **Estado:** la conversión es OBSERVADO (aritmética). Los valores de η y de la red son SUPUESTO/UNKNOWN, y el motivo ya declara «desnivel y red UNKNOWN».
- **Impacto:** acotado. En el central el bombeo es el 15 % de la energía.
- **Recomendación:** añadir al motivo la equivalencia en presión y, como mínimo, un escenario de energía con 40 bar.
- **Esfuerzo:** S.

### D3-06 · P2 · Ninguna prueba cubre energía, escalado, filtro de clase A ni lectura de CSV
- **Evidencia:** `tests/test_geo05_simulador.py` (6 pruebas) cubre la fracción de producción, UNKNOWN de Tw, el paro por viento, el techo, la conservación y una estación sin activos. No prueba:
  - `leer_oficiales` (filtro `verificado == "si"` y clase `A*`);
  - que una cifra de clase C no escale la flota;
  - la aritmética de energía;
  - `flota_declarada: UNKNOWN` cuando falta N oficial.
- **Estado:** OBSERVADO.
- **Recomendación:** tres pruebas sintéticas: (a) clase C ignorada; (b) energía = horas·kW + m³·kWh/m³ con números sencillos; (c) un dominio sin cañones oficiales da `flota_declarada` UNKNOWN.
- **Esfuerzo:** S.

### D3-07 · P2 · `kw_maquina` está escrito en el código aunque procede de una ficha, contra lo que dice la docstring
- **Evidencia:**
  - La docstring (líneas 7-8) dice: «los que proceden de fuente verificada se leen de `docs/datos/innivacion/*.csv` y nunca se escriben aquí».
  - Sin embargo, `kw_maquina: 22.0` está fijo en las líneas 45, 49 y 53, con su motivo («Ficha TechnoAlpin TR10/TT10, clase B»). El CSV da 21,8 (TR10) y 22 (TT10), así que la cifra coincide.
- **Estado:** OBSERVADO. Es una incoherencia documental, no un dato inventado.
- **Recomendación:** leer el valor del CSV o corregir la docstring.
- **Esfuerzo:** S.

### D3-08 · P2 · La cota de 12 l/s de DEMACLENKO tiene verificación «parcial» (procede del extracto de un buscador) y el motivo no lo dice
- **Evidencia:** en `fichas-fabricantes.csv`, la fila Titan 4.0 `caudal_agua_max` = 12 l/s tiene `verificado = parcial` y la nota «Leído por el extracto del buscador; la descarga directa está bloqueada por robots.txt». `MOTIVOS["q_nom_ls"]` la usa como cota sin esa reserva.
- **Estado:** OBSERVADO.
- **Recomendación:** añadir «(verificación parcial)» al motivo.
- **Esfuerzo:** S.

### D3-09 · P2 · Los tres escenarios mueven todos los parámetros a la vez: no hay análisis de sensibilidad
- **Evidencia:** `SUPUESTOS` (líneas 42-55) cambia 13 parámetros juntos. Del conservador al favorable la energía de Grandvalira pasa de 108,7 a 557,8 MWh y el agua de 9 100 a 142 065 m³ (×15,6), y no se puede atribuir esa diferencia a ningún parámetro.
- **Estado:** OBSERVADO. Los escenarios no son probabilidades, y el script lo advierte (líneas 6 y 256).
- **Recomendación:** un análisis de uno en uno (*tornado*) sobre q_nom, tw_arranque, eta, kw_maquina y kwh_bombeo_m3.
- **Esfuerzo:** M.

### Comprobaciones superadas (sin hallazgo)
- **Ningún caudal de fabricante inventado** (OBSERVADO):
  - TechnoAlpin TR10, TR9, TT10 y TL8, y MND PEAK+ y Peak, figuran con `caudal_agua = UNKNOWN` y la nota «UNKNOWN no es cero».
  - DEMACLENKO declara 12 l/s (Titan 4.0) y 11 l/s (Silent X 3.0) como máximos.
  - El script no lee ni escribe ningún caudal de fabricante: `q_nom_ls` es SUPUESTO y lo dice.
- **`hidraulica_UNKNOWN` donde no hay dato:** Masella no tiene caudal simultáneo de clase A y aparece `hidraulica_UNKNOWN` en ambos ámbitos (OBSERVADO). Ordino Arcalís (950 m³/h) y Pal Arinsal (1 640 m³/h) tienen techo pero ningún cañón OSM, y salen `UNKNOWN` «no es cero» (OBSERVADO).
- **Cada supuesto con motivo:** `MOTIVOS` cubre las 16 claves de cada escenario. Lo garantiza `test_every_assumption_has_reason` (OBSERVADO). La calidad de algunos motivos se discute en D3-01, D3-04, D3-05 y D3-08.
- **Asignación espacial:** los 573 objetos OSM de Andorra se asignan a Grandvalira, con longitudes entre 1,613 y 1,733 E, el sector de Grandvalira. Ninguno queda al oeste de 1,55 E, donde están Pal y Arcalís. El total coincide con el recuento de Andorra de `agregados` (573, clase C). La asignación es coherente (OBSERVADO). Que Pal y Arcalís no tengan cañones en OSM es un vacío de cartografía, no un cero.
- **Escalar antes de aplicar el techo** (líneas 194-195): el orden es correcto (OBSERVADO).

## 4. Lo no comprobado
- **Fuentes externas:** no he abierto las URL. La autenticidad de 6 250 m³/h, 795, 950 y 1 640 m³/h (prensa del operador) y de los valores de las fichas es UNKNOWN para mí. Tampoco sé si 6 250 m³/h corresponde solo a Grandvalira o a Grandvalira Resorts: la fila dice «Grandvalira».
- **Literatura de umbrales:** no he comprobado la literatura de `tw_arranque` (−2 a −4 °C, «INNIVACION-INVENTARIO §2»).
- **Entrada meteorológica:** no he revisado la Tw de E3 (`innivacion.json`) ni su cálculo, que quedan fuera del alcance de D3. El subsistema de conservación lo he leído pero no lo he validado físicamente.
- **Física de la red:** pérdidas de carga, elevación entre embalses y cañones, número de salas de bombeo y almacenamiento: todo UNKNOWN, también en el código.
- **Verificación independiente:** no hay informe del `testing-reality-checker`, ni observaciones reales ni telemetría para contrastar ninguna producción.

## 5. Veredicto: **ACEPTA CON RESERVAS**

| Criterio del paquete | Resultado |
|---|---|
| Cada supuesto con motivo | Cumple formalmente (prueba en verde). Reservas de contenido en D3-01, D3-04, D3-05 y D3-08 |
| `hidraulica_UNKNOWN` donde no hay dato | Cumple |
| Flota solo con cifra clase A | Cumple (solo Masella con 587 A; Grandvalira UNKNOWN). Reserva estadística sobre la representatividad (D3-03) |
| Ningún caudal de fabricante inventado | Cumple |
| Aritmética y unidades | Cumple: recálculo independiente idéntico (202,2 MWh; 24,8 MWh) |

No hay ningún P0. Las reservas P1 (D3-01 a D3-03) no invalidan la implementación, pero deberían resolverse o declararse antes de presentar cifras de Grandvalira en el escenario favorable o de la flota de Masella como algo más que un ejercicio paramétrico. Esta revisión **no autoriza** fusionar ni publicar; la decisión es del usuario.
