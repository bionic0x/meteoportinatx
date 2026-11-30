# SEPI-OPS · Auditoría de la altura de nieve (HS) y del SWE disponibles en la fecha de emisión

**Fecha:** 29-11-2026. **Estado:** auditoría de disponibilidad, sin verificar de forma independiente. No evalúa
ningún modelo ni modifica F05.
**Pregunta:** para los modelos operacionales del protocolo SEPI-P (M0c-O y M0d-O, hoy en UNKNOWN), ¿qué estado
inicial de HS o de SWE existe **de verdad el día de emisión**, sobre todo el **1 de marzo** (P3, el único periodo
con PASS-R en F05)?

Reproducción:

```bash
python scripts/sepi/ops_snow_audit.py --mf-dir DIR --nivo-csv donnees_nivologiques_2026.csv.gz
```

Datos en [`datos/sepi-ops/`](datos/sepi-ops/): `estaciones_nieve.csv` y `metadatos.json`, con los SHA-256 de origen.

## 1. Conclusión

1. **Hay un SWE modelado diario, abierto y con un día de retraso, en los seis macizos.** Es el fichero
   «Modèle de Simulation Nivologique» de Météo-France, el mismo «CSV abierto de S2M» que ya usa SEPI. Es el
   candidato natural para el SWE₀ de M0c-O.
2. **No hay ningún SWE observado en la zona:** la carga de nieve de Météo-France está vacía en todas las estaciones
   y la XEMA no mide SWE.
3. **Sí hay altura de nieve observada el 1 de marzo en casi todos los años** en nivosas y estaciones de alta
   montaña de los dos lados. Sirve de contraste independiente del modelo, o como predictor alternativo en un
   protocolo nuevo.
4. **Lo que falta no es el dato, sino saber si es el de la fecha de emisión.** Para un modelo «O» hay que saber si
   el valor publicado el 1 de marzo se revisa después. Eso solo se puede medir guardando copias diarias desde
   ahora: es la tarea **DATA-PERSIST**.

## 2. Hallazgos (OBSERVADO salvo indicación)

| ID | Sev. | Hallazgo | Evidencia |
|---|---|---|---|
| OPS-01 | P0 | El **«Modèle de Simulation Nivologique»** (Météo-France, Licence Ouverte 2.0) publica **cada día** `neigetot` (cm) y `equivalent_eau` (kg/m² = mm de SWE) por macizo, altitud (600–3.000 m), orientación y pendiente, desde el 01-08-1958. Hoy (29-11-2026) el fichero de 2026 llega hasta el **28-11-2026**: **retraso de un día**. Tiene valor a 2.100 m en llano el 1 de marzo en los macizos 69–74. | API de data.gouv; `metadatos.json` (`ultima_fecha`, `valor_1_marzo_2100_llano`) |
| OPS-02 | P0 | **No se sabe si los valores se revisan después de publicarse** (UNKNOWN). El SWE₀ del 1 de marzo de 2026 que leyó F04 (descarga del 27–28-11) coincide con el de hoy (Andorra 245, Capcir 363, Cerdagne 634 mm), pero eso solo prueba estabilidad durante uno o dos días. Una reejecución posterior (por ejemplo, con otro forzamiento) cambiaría la serie. | `docs/datos/sepi-f04/bimonthly_metrics.csv` frente al fichero de hoy |
| OPS-03 | P1 | **Ningún SWE observado:** `CHARGENEIGE` está vacía en todas las estaciones de los departamentos 09 y 66 (2010–2026), y la XEMA no tiene variable de SWE. | `estaciones_nieve.csv` |
| OPS-04 | P1 | **Altura de nieve observada en la ventana del 27-feb al 1-mar (2010–2026):** <br>• Nivosas de Météo-France: Puigmal (2.471 m) y Port d'Aula (2.140 m), 17/17 años; Canigó (2.160 m), 15. <br>• Estaciones de esquí: Les Angles y Porté-Puymorens, 16; Beille, 17; Ascou-Pailhères, 16. <br>• XEMA: Malniu (2.229 m), Cadí Nord, Núria y Certascan, 17/17; Salòria (2.451 m), 16; Ulldeter, 15. | `estaciones_nieve.csv` |
| OPS-05 | P1 | **Andorra (macizo 71):** no hay estación de HS en estas redes. Salòria está fuera, al suroeste. El acceso y el archivo de las estaciones del SMA siguen en **UNKNOWN**. | `estaciones_nieve.csv` |
| OPS-06 | P2 | **Boletín de aludes (BRA):** es una estimación del predictor **tal como se emitió**, con altura de nieve en laderas norte y sur a tres altitudes por macizo. Archivo abierto «desde 2018» en data.gouv (una reutilización cita marzo de 2016). Da HS y no SWE, con pocos años. No se ha descargado. | Ficha de data.gouv; descriptivo del XML del BRA |
| OPS-07 | P2 | **Satélite y reanálisis no sirven como SWE₀ de macizo:** <br>• El SWE de Copernicus (5 km, microondas pasivas) está pensado para zonas llanas. <br>• ERA5-Land (9 km) se publica con unos 5 días de retraso en ERA5-Land-T y requiere CDS. <br>• La cubierta fraccional HR-S&I (20 m, desde 2016) da extensión de nieve, no SWE. Útil solo como contraste espacial. | Documentación de CLMS y C3S |

## 3. Qué permite y qué no (decisiones del titular)

| Uso | Viabilidad | Condición |
|---|---|---|
| **M0c-O / M0d-O prospectivos** (a partir de marzo de 2027) | **Viable** | Guardar cada día una copia del fichero del año en curso para los macizos 69–74 (DATA-PERSIST) y emitir con el valor de la copia del día de emisión |
| **Medir las revisiones del CSV** | Viable desde ya | Las mismas copias diarias, comparadas entre sí. Unas semanas de invierno bastan para ver si hay revisiones |
| **Evaluación retrospectiva de M0c-O (1991–2025)** | **UNKNOWN** | Requiere saber cómo se revisa. Tratar el CSV actual como «disponible en la fecha» sería un supuesto que habría que declarar, en un análisis nuevo y etiquetado «cuasi-operacional», **no un ajuste de F05** |
| **HS observada como predictor** (en lugar de SWE₀) | Viable con datos | Exige un protocolo nuevo, registrado antes de ejecutarlo. La conversión de HS a SWE por densidad añade error |
| **Contraste de la ruptura de 2002** | Viable en parte | HS observada en nivosas y XEMA desde ~1996–2009, frente al CSV. CERRA-Land requiere CDS |

## 4. Próximos pasos propuestos

1. **Copias diarias del fichero del año en curso**, extracto 69–74 en llano y todas las altitudes: **unos 77 kB
   comprimidos al día** con todo el año hasta la fecha, que es lo necesario para ver revisiones de días pasados.
   Unos 28 MB al año. Con orientaciones y pendientes serían unos 1,2 MB al día. Empezar en cuanto se resuelva el
   almacenamiento (DATA-PERSIST). Cuanto antes empiece, antes habrá un invierno completo de
   revisiones medidas.
2. **Pedir al SMA** el acceso y el archivo de HS de Andorra.
3. **Descargar y auditar el archivo XML del BRA**, primero su cobertura en los macizos 69–74.
4. **Ningún cambio en F05.** Cualquier combinación de estado inicial y tendencia, o el uso de HS observada, va en
   un protocolo nuevo.

## 5. No cubierto

- Calidad de las series de HS (saltos, cambios de sensor) y su representatividad frente al macizo a 2.100 m.
- Ficheros diarios QUOT de Météo-France: este informe usa los horarios HOR; la auditoría de QUOT está en
  `SEPI-INVENTARIO-FUENTES.md`.
- Red NIVOBS del ICGC y observaciones manuales de nivología.

## 6. Archivo diario del estado nival (30-11-2026)

**Estado: preparado e inerte.** Empieza solo cuando DATA-PERSIST esté activo y haya superado su lista de
aceptación (`DATA-PERSIST.md` §4, paso 5). Nada de esto modifica F05 ni evalúa ningún modelo.

- **Captura:** ya la hace DATA-PERSIST. El ciclo de las 00:53 UTC de `archive.yml` añade cada día el extracto
  `nivo/simulacion_nivologica_69-74_llano.csv.gz`: macizos 69–74, llano, todas las altitudes y **todo el año hasta
  la fecha**, que es lo que permite ver si cambian días pasados. Su SHA-256 queda en el manifiesto encadenado.
- **Medida de revisiones:** `scripts/sepi/nivo_revisions.py`, con pruebas en `tests/test_nivo_revisions.py`:
  - **`revisiones.csv`:** cada cambio entre copias de una misma clave (macizo, fecha simulada, altitud), con las
    dos copias implicadas;
  - **`serie_en_emision.csv`:** el valor de cada fecha en la **primera** copia que la contiene, con la hora de esa
    copia. Es la serie «disponible en la fecha de emisión» que necesita un M0c-O prospectivo;
  - **`resumen.json`:**
    - copias leídas y copias descartadas (las que no cuadran con el SHA-256 del manifiesto);
    - **días sin copia**, declarados y nunca rellenados;
    - claves revisadas y cambio máximo por variable.
- **Separación de resultados.** La serie del archivo es **prospectiva y observada en el archivo**. La serie
  descargada hoy para años pasados sigue siendo **retrospectiva**: no se mezclan ni se presenta la segunda como
  disponible en su fecha.
- **Límites:**
  - una sola captura al día; si falla el ciclo de las 00:53 UTC, ese día queda sin copia;
  - un día sin copia no permite afirmar que no hubo revisión ese día;
  - la cadena de hashes no prueba que nadie manipulara el archivo.
- **Propuesta, fuera de este cambio:** reintentar la captura nival en el siguiente ciclo cuando el día aún no
  tenga copia. Requiere tocar `archive.yml`, que hoy está en revisión en otro PR.
