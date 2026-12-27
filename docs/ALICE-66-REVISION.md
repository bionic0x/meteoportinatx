# ALICE-66 · Revisión independiente del sprint

Estado a 27 de diciembre de 2026. **Investigación experimental.** No es un aviso, no es un estudio de inundabilidad y no
sirve para atribuir responsabilidades. Marcas: OBSERVADO, SUPUESTO, UNKNOWN.

## Conclusión

**La lluvia de radar se confirma en origen. Los resultados hidráulicos todavía no se pueden usar:** dependen del limitador del
modelo más que del terreno.

## Qué se ha revisado

- El informe del sprint, sus gráficas y `ALICE66-base.zip`: código, entradas y ensayo hidrológico. El modelo base se ha ejecutado.
- El archivo público de OPERA NIMBUS, leído directamente: 410 GeoTIFF, con la lluvia de cada hora del 28-09 al 12-10-2025.
- **No revisado:** `ALICE66.zip`, el paquete final (30 MB, por encima del límite de descarga disponible). Las cifras hidráulicas
  finales del sprint no se han podido reproducir.

## Hallazgos

| ID | Sev. | Hallazgo | Acción | Esfuerzo |
|---|---|---|---|---|
| R1 | P0 | El limitador domina calados y superficies; ninguna malla está certificada | Cambiar a un esquema inercial con paso adaptativo | L |
| R2 | P1 | El factor de ajuste 2,783 no es trasladable a Portinatx | Corregir con varios pluviómetros y dar un rango | M |
| R3 | P1 | OPERA cubre los días previos, que el sprint rellenó con IMERG | Repetir la humedad previa con OPERA | M |
| R4 | P1 | La obstrucción se aplica a la abertura del modelo, no a la real | Medir la abertura sobre el terreno | M |
| R5 | P2 | La correlación de 0,987 depende de una hora | No usarla como medida de calidad del radar | S |
| R6 | P2 | Los HDF5 figuran como denegados, pero responden en el almacén S3 | Actualizar el estado de adquisición | S |

## R1 · El limitador hidráulico (OBSERVADO en el modelo base)

En `route.cpp`, línea 24, lo que pasa de una celda a otra en cada paso no puede superar 0,125 veces el calado ni 0,125 veces el
desnivel. Consecuencias:

- la velocidad queda limitada a 0,125 · malla / paso: 0,125 m/s con 1 m y 1 s;
- en pendientes suaves el agua se difunde según 0,125 · malla² / paso. Afinar la malla exige reducir el paso con el cuadrado.

Caso IMERG–Sant Joan con obstrucción del 75 %, ordenado por malla² / paso:

| Malla | Paso | malla² / paso | ZPI 83 con más de 0,1 m | Calado máximo |
|---|---|---|---|---|
| 1 m | 1 s | 1 | 4.475 m² | 23,08 m |
| 2 m | 0,5 s | 8 | 3.144 m² | 8,65 m |
| 4 m | 2 s | 8 | 3.177 m² | 8,75 m |
| 2 m | 0,25 s | 16 | 2.518 m² | 5,58 m |
| 4 m | 1 s | 16 | 2.449 m² | 5,68 m |
| 2 m | 0,125 s | 32 | 1.980 m² | 3,75 m |
| 4 m | 0,5 s | 32 | 1.693 m² | 3,74 m |
| 4 m | 0,25 s | 64 | 1.429 m² | 2,54 m |
| 4 m | 0,125 s | 128 | 1.290 m² | 1,71 m |

- Con el mismo cociente, mallas distintas dan casi el mismo calado máximo. La superficie coincide con cocientes de 8 y 16; con
  32 difiere un 17 %, así que también hay efecto de la malla.
- **El limitador explica los 23,08 m de la entrada.** Con la entrada aislada, sin puente ni lluvia, y malla de 1 m, bajar el paso
  de 1 a 0,25 s reduce el calado de 23,06 a 11,91 m.
- Los 4.056 m² del sprint a 1 m y 1 s no son una prueba de convergencia de la malla.
- **Tampoco vale el resultado de 4 m y 0,25 s:** la superficie sigue bajando al reducir el paso.
- Que la masa cierre no lo detecta: el residuo es pequeño en todos los casos.

**Puente y ZPI 83.** En el modelo base la superficie de la ZPI 83 es la misma con obstrucción del 75 y del 100 %: 1.429 m² con
IMERG–Sant Joan y 635 m² con IMERG. Es un indicio de separación, no una prueba, por lo anterior.

## Radar OPERA (OBSERVADO)

Los puntos del puente y del socavón caen en el mismo píxel de 2 km.

| Dato del 12-10-2025 | Sprint | Lectura propia |
|---|---|---|
| Máximo en una hora, Portinatx, 07:30–08:30 CEST | 38,61 mm | 38,6 mm |
| Intensidad a las 08:00 CEST | 77,06 mm/h | 77,06 mm/h |
| Portinatx, 05–11 UTC | 48,32 mm | 48,38 mm |
| Sant Joan, 23 horas comparables | 20,72 mm | 20,72 mm |

Acumulado por día UTC, sin corregir:

| Día | Radar, Portinatx | Radar, Sant Joan | Estación secundaria |
|---|---|---|---|
| 30-09 | 57,0 mm | 44,0 mm | No comparada aquí |
| 09-10 | 21,2 mm | 21,5 mm | No comparada aquí |
| 10-10 (faltan 00–05 UTC) | 6,2 mm | 9,6 mm | 30,4 mm |
| 11-10 | 9,0 mm | 28,1 mm | 65,2 mm |
| 12-10 | 48,4 mm | 20,7 mm | 70,2 mm |

La fila del día 10 compara solo las horas con dato de radar. También faltan 5 horas del 03-10. Un hueco no es ausencia de lluvia.

- **R2.** El factor mejora el error medio solo por la hora máxima. En el resto lo empeora: de 0,49 a 0,63 mm. La razón diaria entre
  estación y radar va de 2,3 a 3,4. En Portinatx daría unos 134 mm en seis horas y 107 en una: sin contraste local, UNKNOWN.
- **R3.** El radar da el día 11 un tercio de lluvia en Portinatx que en Sant Joan. Cambia la humedad previa. Aun así, al repetir los
  243 miembros con el píxel de Portinatx, la contribución mediana de Ex-Gabrielle sigue en 0 m³; superan 1 m³ 54 miembros. Con el
  factor 2,783, la mediana es de 8,8 m³ y lo superan 130. Es un píxel, no la media de la cuenca.
- **R5.** Sin la hora de 57,4 mm la correlación baja de 0,987 a 0,55. Con 67 horas del 10 al 12 es de 0,89. Los datos favorecen que
  la estación marque el final de la hora y descartan el inicio, pero el apoyo descansa en pocas horas intensas; en los días 10 y
  11 no se descarta un desajuste de una hora.
- **Redacción recomendada:** «El radar indica un núcleo intenso sobre Portinatx y su entorno», en lugar de «confirma». En la hora
  máxima los píxeles contiguos van de 13 a 44 mm, NIMBUS usa solo la elevación más baja y no hay pluviómetro local.

## R4 · La abertura del puente

El modelo usa tres bandas de 8 m y cierra la tercera. El 75 % de obstrucción deja 4 m de los 16 m útiles **del modelo**. El corte
muestra vaguada baja en más anchura, pero el lecho bajo el tablero está interpolado y el espesor del tablero, 0,8 m, es
SUPUESTO. La abertura real es UNKNOWN.

## Urbanización

Las tres parcelas del ensayo ya estaban construidas en la ortofoto de 2024: existían durante Alice. No deben confundirse con la
UA-06PO, cuya obra es posterior ([revisión de ALICE-URBAN](ALICE-URBAN-REVISION.md)). Los 78,75 m³ que añade su sellado son muy poco frente
a los volúmenes medianos del torrente, de 13.779 m³ o más.

## Orden propuesto para ALICE-67

1. Cambiar el esquema hidráulico por uno inercial con paso adaptativo y repetir la convergencia.
2. Sustituir IMERG por OPERA en los días previos, con los huecos marcados.
3. Corregir el radar con varios pluviómetros y dar la lluvia como rango.
4. Medir la abertura del puente.
5. Después, colectores, erosión e integración con ALICE-URBAN.

## Reproducir

Radar, desde el almacén público, sin credenciales:

```python
import rasterio
from rasterio.warp import transform
base = "/vsicurl/https://s3.waw3-1.cloudferro.com/openradar-archive/"
ruta = base + "2025/10/12/OPERA/COMP/OPERA@20251012T0630@0@ACRR.tiff"   # hora final, UTC
with rasterio.open(ruta) as d:
    x, y = transform("EPSG:4326", d.crs, [1.51892], [39.10931])
    print(next(d.sample([(x[0], y[0])])))   # mm en 60 min y calidad; -9999000 = sin dato
```

Hidráulica, desde la carpeta de `ALICE66-base.zip`, con los argumentos malla, paso, obstrucción, mezcla y sellado:

```bash
g++ -O3 -march=native -ffast-math -shared -fPIC route.cpp -o route.so
python model.py 4 0.5 75 1 0
```

## Verificación y límites

- Un agente independiente intentó refutar ocho conclusiones. Confirmó R1, R2 y R6, las lecturas del radar y obligó a matizar
  el resto. Suyos son el ensayo de la entrada aislada y la repetición de los 243 miembros. No revisó las filas de 2 m ni la de
  4 m y 2 s, ni la redacción final.
- La estación de Sant Joan es una transcripción secundaria, no el original de AEMET.
- No se han comprobado los 208 archivos del sprint uno a uno, ni el contenido de los HDF5: solo que responden.

## Fuentes

- EUMETNET OPERA, compuesto NIMBUS, Open Radar Data, CC BY 4.0.
- Informe, gráficas y paquete base ALICE-66 del 26-12-2026, aportados por el responsable del proyecto.
