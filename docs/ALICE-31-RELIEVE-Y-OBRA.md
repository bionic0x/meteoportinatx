# ALICE-31 · Relieve, cruces y obra de la UA-06PO en Portinatx

Estado a 25 de diciembre de 2026. **Investigación experimental.** No es un aviso, no predice inundaciones y no
sustituye a AEMET, Protección Civil ni al organismo de cuenca. Marcas: OBSERVADO, SUPUESTO, UNKNOWN.

## Qué cambia para ALICE

1. **El MDT de 5 m no debe usarse sin corregir en el cruce de la C-733 con el torrente.** Cierra el paso a la cota de
   la carretera y retiene en el modelo unos 11.000 m³ (8.700–13.700 por el redondeo de sus cotas a metros enteros).
2. **El MDT50cm V2 tampoco mide la abertura.** Bajo el tablero está interpolado. Hay que calcular con paso abierto y
   con paso cerrado y dar el resultado como rango.
3. **La obra de la UA-06PO es posterior a Alice.** La reconstrucción del episodio va con la ladera arbolada; el estado
   actual es otro escenario.

## Datos recibidos

| Dato | Estado | Identidad |
|---|---|---|
| MDT50cm V2, hojas 0773 1-3, 1-4, 2-3 y 2-4 | OBSERVADO, sin huecos en la zona | SHA-256 en la tabla siguiente |
| LiDAR NPC03, cuadrícula 372-4330 | OBSERVADO, vuelo del 16-04-2024 | `40efe2634b18207e621e7563a33a296e40b7dfa2a46e8212af01968e6b456e37` |
| Sentinel-2 L2A, 68 fechas útiles, abril de 2025 a diciembre de 2026 | OBSERVADO, píxel de 10 m | tesela 31SCD |
| Catastro INSPIRE 07050 | Pendiente | – |
| Resto de cuadrículas NPC03 | Pendiente | – |

| Hoja | SHA-256 |
|---|---|
| 1-3 | `05af27f7cef139ec28824d3083594089b0f3881ef246cac7c40dcdb920ca1f82` |
| 1-4 | `f8de84cc6509a3552d3abd731afea569c650e107e112b51fe6fa74bbb2f364a3` |
| 2-3 | `9d73fd92673da2cc3e3fb30cae546a94ddecc91e2a94cb1aafd0fabf4488e058` |
| 2-4 | `a067622e9c0778e011c6379871cdbd47b0900a6f674fea078d506806fe01da33` |

Los originales no se guardan en el repositorio. La referencia vertical no figura en los archivos: **UNKNOWN**.

## Los dos cruces

![Relieve de los dos cruces y perfiles de cada cauce](datos/alice31/relieve-cruces.png)

| | A · Torrente principal | B · Barranco lateral (C-1) |
|---|---|---|
| Superficie aguas arriba | 179 ha (210 ha hasta la salida) | 2,7 ha; 3,4 ha en el proyecto |
| Estructura | Tablero clasificado como puente, unos 50 × 11 m | Sin tablero clasificado |
| Cota de la calzada | 17,2–18,0 m | unos 18,4 m |
| Paso inferior | **UNKNOWN en toda la longitud** | Tubería: **UNKNOWN** |

![Cortes de la nube LiDAR en los dos cruces](datos/alice31/cortes-lidar.png)

El láser entró menos de 1 m bajo el tablero. Los 50 m son longitud de tablero, no luz libre. El tubo de 1.500 mm del
proyecto corresponde al vial 1, una calle nueva, no a la carretera existente.

## La obra vista por Sentinel-2

![Imágenes y evolución de la vegetación en la obra](datos/alice31/sentinel2-obra.png)

- La vegetación seguía intacta el 18-10-2025, tras Alice. Baja desde mediados de noviembre de 2025 hasta febrero de 2026.
- Superficie afectada: unas 2,6 ha (2,2–2,9 según el umbral), de las que unas 1,8 ha están dentro de la UA-06PO. Unas 2,3 ha vierten al torrente y 0,4 ha a C-1, según el
  relieve de 2024.
- Que haya asfalto es un testimonio local, pendiente de foto fechada: a 10 m no se distingue de tierra desnuda.

## Sensibilidad de la escorrentía

Aumento relativo del coeficiente de escorrentía (5.2-IC) respecto al pinar, si **toda** la zona alterada fuera de un tipo:

| Lluvia diaria | C-1, tierra suelta | C-1, asfalto | Torrente, tierra suelta | Torrente, asfalto |
|---|---|---|---|---|
| 40 mm | +60 % | +266 % | +4 % | +18 % |
| 60 mm | +25 % | +87 % | +2 % | +6 % |
| 100 mm | +14 % | +37 % | +1 % | +3 % |
| 255 mm | +5 % | +10 % | +0,4 % | +0,7 % |

El efecto relativo es mayor con lluvias moderadas y en C-1. Con 40 mm el pinar casi no escurre, así que un porcentaje
alto parte de un caudal muy pequeño. Los umbrales del suelo alterado son SUPUESTOS. No se incluyen velocidad, arrastres,
drenaje construido ni saturación previa. El método reproduce los coeficientes impresos en el proyecto (0,61 y 0,64).

## Reproducir

```bash
python scripts/alice31_escorrentia.py
python scripts/alice31_sentinel2.py --antes S2C_20250710 S2C_20250809 S2A_20250831 \
  --despues S2C_20260705 S2B_20260809 S2B_20260829 --execute
```

El segundo necesita `numpy`, `rasterio` y red. Con esas seis escenas da 2,70 ha.

## Verificación y límites

- Un agente independiente recalculó relieve y LiDAR. Corrigió dos lecturas iniciales: «presa falsa» y «paso abierto».
- Sentinel-2 y la sensibilidad se verificaron el 25-12-2026. La identidad de C-1 sigue sin verificación independiente.
- El LiDAR es 18 meses anterior a Alice. No se ha verificado el estado de los pasos el día del episodio.
- Nada de esto atribuye daños ni acredita obra ejecutada o incumplimientos.

## Fuentes

- MDT50cm-cob3 y LiDAR-PNOA-cob3 2022-2025, CC BY 4.0, scne.es.
- Contiene datos Copernicus Sentinel modificados (2025-2026).
- Proyecto de urbanización UA-06PO, parte I (2021), y su documento ambiental (2023).
