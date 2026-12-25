# Albedo espectral de Col de Porte: control de calidad

Experimental. No calibra ningún modelo ni cambia avisos. Fuente: Picard, Arnaud y Dumont (2017), [DOI 10.1594/PANGAEA.874272](https://doi.org/10.1594/PANGAEA.874272), CC BY 3.0. Original archivado: `Calibrated_snow_surface_albedo.nc`, SHA-256 `630236e1c78e598e204fad0a331fa1d88c271918ce60091ef8c53e33be807c52`.

## Por qué estaba en cuarentena

El original tiene 846 espectros de 1480 longitudes de onda (enero a abril de 2014), y 381.036 de sus valores quedan fuera de 0–1. No se sabía si era un problema de lectura o del dato.

**Es del dato, no de la lectura.** No hay valores de relleno, el formato declara fracción y los espectros son suaves. Los valores imposibles se concentran en espectros enteros, casi todos por encima de 1.

**El proveedor no los filtró.** Su ficha dice que el archivo contiene el albedo calibrado con el sol a menos de 75° del cenit. Los controles de calidad que describe (error del ajuste y día despejado) se aplicaron solo a la tabla de superficie específica e impurezas.

**Causa probable:** nieve sobre el sensor que mira al cielo. Recibiría menos luz de la real y el cociente saldría demasiado alto. Encaja con que ocurra en rachas de días y con que el infrarrojo salga más brillante que el visible. Es una inferencia: no se ha contrastado con el diario de la estación.

## Reglas

`scripts/nivo_albedo_qc.py` clasifica cada espectro. No corrige, recorta ni rellena nada.

| Estado | Motivo |
|---|---|
| Imposible | Algún valor fuera de 0–1 entre 400 y 900 nm |
| Dudoso | A 90 minutos o menos de un espectro con el visible por encima de 1,05 |
| Dudoso | Salto de más de 0,10 en el visible respecto a los válidos de ±3 h del mismo día |
| Dudoso | Forma impropia de la nieve: cociente 1030/870 nm fuera de 0,40–0,90, o 870 nm por encima del visible en más de un 5 % |
| Utilizable | Ninguno de los anteriores |

Los límites son criterios propios, no umbrales de los autores. Entre 900 y 1050 nm el ruido crece: ahí cada valor necesita además su propia comprobación de rango.

## Resultado

| Estado | Espectros |
|---|---:|
| Utilizable | 486 (57 %) |
| Dudoso | 75 (9 %) |
| Imposible | 285 (34 %) |

Hay espectros utilizables en 76 de los 103 días, y tres o más en 65. El detalle por espectro está en [`nivo-albedo-qc-20261225.json`](datos/geo-obs/nivo-albedo-qc-20261225.json).

**Los días perdidos no son al azar.** Faltan 27 días en rachas, probablemente de nevada, así que lo utilizable representa mal la nieve recién caída.

## Comparación con los autores: no superada

La [tabla de PANGAEA](https://doi.pangaea.de/10.1594/PANGAEA.874272?format=textfile) (SHA-256 `f0a516b064131da0572115c5da90ba5330b8a243d23b34c6a4ffee6a2b02fa29`) da las 1548 horas en que los autores aceptaron su ajuste. Las reglas y los límites se guardaron en el commit `1a51a61` antes de descargarla. La copia archivada el 22-12-2026 no servía: era una página web.

| Comprobación (321 horas coincidentes) | Resultado | Exigido | ¿Cumple? |
|---|---:|---:|---|
| No «imposible» | 89,1 % | 95 % | No |
| «Utilizable» | 79,8 % | 90 % | No |

**Veredicto: incoherente.** Y no parece que fallen las reglas: a horas que los autores dan por buenas, el archivo contiene albedos de 2 a 6, incompatibles con un ajuste de error menor de 0,022.

### Los dos ficheros parecen desfasados un día (exploración)

Se repitió la comparación corriendo la tabla días enteros, sin tocar las reglas:

| Tabla corrida | No «imposible» | «Utilizable» | ¿Cumple los dos? |
|---:|---:|---:|---|
| −1 día | 85,4 % | 77,4 % | No |
| 0 | 89,1 % | 79,8 % | No |
| **+1 día** | **97,8 %** | **90,2 %** | **Sí** |
| +2 días | 92,1 % | 86,6 % | No |

De −3 a +3 días, solo +1 cumple. También mejora la relación entre el infrarrojo del archivo y la superficie específica de los autores: de 0,82 a 0,89 en medianas diarias.

**No se sabe cuál de los dos lleva la fecha mal.** Se comparó con la meteorología de 2014 a ambos lados de Col de Porte. En Weissfluhjoch encaja mejor el archivo sin correr; en el Pirineo, la tabla. Es lo que se esperaría si los temporales tardan en cruzar, y no decide. Falta un dato en el propio lugar.

## Límites

- **Las fechas no son fiables a un día.** Mientras no se aclare, no debe cruzarse con fechas de polvo, nevadas o satélite.
- «Utilizable» significa que no hay señal de error, no que el valor sea correcto. Falta una medida independiente.
- Es un solo lugar (1325 m, Alpes franceses) y un solo invierno.
- No se ha aplicado el factor de escala de 0,943 que los autores estiman para su ajuste.
