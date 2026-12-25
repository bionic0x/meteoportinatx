# ALICE-37 · Simulación del cruce y proyecto UA-06PO sobre el terreno

Estado a 25 de diciembre de 2026. **Investigación experimental**: no es un aviso, no reconstruye Alice y no predice
inundaciones. Continúa [ALICE-31](ALICE-31-RELIEVE-Y-OBRA.md).

## Simulación del cruce A según su abertura

La abertura bajo la C-733 es UNKNOWN, así que se comparan hipótesis con caudal constante. Nivel del agua junto al
puente, aguas arriba (m, referencia vertical no declarada); el tablero está a unos 17,3 m:

| Caudal del proyecto | Abierto | Hueco de 8 m | Hueco de 4 m | Hueco de 2 m | Cerrado |
|---|---|---|---|---|---|
| 3,71 m³/s (10 años) | 14,4 | 14,4 | 14,4 | no calculado | 17,5; llega a la calzada en 72 min |
| 12,83 m³/s (100 años) | 14,5 | 14,6 | 14,7–14,8 | 15,7 | 17,6; en 21 min |
| 20,63 m³/s (500 años) | 14,7 | 14,8 | 15,1–15,3 | más de 16,5 | 17,7; en 13 min |

- **Con 4 m o más de hueco libre, la abertura apenas cambia el nivel** en estos caudales. Por debajo sube con rapidez.
- Cerrado, el agua pasa sobre la calzada. Es el caso límite de una obstrucción total, no una situación observada.
- Cambiar la rugosidad (n de 0,035 a 0,08) mueve el nivel de aguas arriba unos 0,1 m. Mallas de 1 y 2 m coinciden en
  0,0 m con paso abierto y en 0,1–0,3 m con hueco de 4 m.
- No incluye: presión bajo el tablero, pilas, arrastres, obstrucción progresiva, tubos, edificios ni marea. El lecho bajo
  el puente está interpolado.
- Validado con casos teóricos: agua en reposo, calado normal de Manning, conservación de masa y llenado. **No** está
  validado con niveles observados.

## Plano de la página 25 georreferenciado

![Proyecto UA-06PO sobre el relieve de 2024 y sobre Sentinel-2 de 2026](datos/alice31/ua06-sobre-terreno.png)

- Ajuste por semejanza con la curva de la C-733, la horquilla de Ses Formigues y la superficie impresa de la zona verde.
  Precisión estimada: 5–10 m.
- Contraste independiente: el 100 % de los 66 píxeles de calle proyectada perdió vegetación entre los veranos de 2025 y
  2026. Sentinel-2 no se usó en el ajuste. **Las calles se han abierto siguiendo ese trazado**; el pavimento no se
  distingue a 10 m.
- El vial 1 cruza el barranco lateral cerca de (372180, 4329816), donde recoge 1,9 ha, y baja junto a él hasta salir a la
  C-733 al lado del cruce B.

| Superficie del proyecto | Total | Vierte al torrente | De ella, al barranco lateral |
|---|---|---|---|
| Calles | unos 6.800 m² | 6.100 m² | 1.200 m² |
| Espacio libre público | unos 7.900 m² | 7.900 m² | 3.000 m² |

El reparto usa el relieve de 2024, anterior a la obra: una calle nueva puede desviar el agua.

## Estado de las prioridades

| | Acción | Estado |
|---|---|---|
| P0 | Documento ambiental de marzo de 2024 | No localizado. El público es de octubre de 2023 |
| P0 | Subsanación de octubre de 2024 | No localizada en el expediente público |
| P0 | Auditorías, actas y fotografías | No localizadas |
| P0 | Obras existentes durante Alice | Sentinel-2: vegetación intacta el 18-10-2025. Ninguna obra visible a 10 m |
| P0 | Georreferenciar la página 25 | Hecho |
| P1 | Intersectar la UA-06PO con las subcuencas | Hecho para calles y zona verde; faltan las parcelas |
| P1 | Digitalizar pavimentos y SUDS | Calles hechas según proyecto. SUDS: UNKNOWN, sin plano |
| P1 | Conexiones con los cruces A y B | Trazado contrastado; tubos UNKNOWN |
| P2 | Escenarios contrafactuales de urbanización | Sensibilidad previa en ALICE-31; falta con parcelas edificadas |

Sin verificación independiente todavía. Datos: MDT50cm-cob3 CC BY 4.0 scne.es; Copernicus Sentinel modificados
(2025-2026); plano AI-06 (octubre de 2021) del documento ambiental de la UA-06PO.
