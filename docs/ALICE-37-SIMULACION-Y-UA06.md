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

## Parcelas y escenarios de urbanización

Superficies impresas en el plano AI-06, repartidas según el relieve de 2024. Las dibujadas difieren de las impresas un
3,5 % como máximo.

| Uso | Superficie | Vierte al torrente | De ella, al barranco lateral |
|---|---|---|---|
| Calles | 6.590 m² | 5.894 m² | 1.177 m² |
| E-P2, plurifamiliar | 3.542 m² | 743 m² | 0 |
| E-U2, diez unifamiliares | 13.683 m² | 13.682 m² | 0 |
| Equipamiento | 1.815 m² | 1.815 m² | 28 m² |

**Nada de esto vierte por encima del puente A: 0 m².** Según el relieve de 2024, el agua de la urbanización entra al
torrente aguas abajo de ese cruce. Afecta al cruce B, a Ses Formigues y al tramo final, no al nivel bajo el puente.

Escorrentía añadida en el episodio respecto al pinar, por el método del número de curva:

| Lluvia | Pinar, torrente | Obra actual | Construido | Construido, con SUDS de 25 mm |
|---|---|---|---|---|
| 40 mm | 1.090 m³ | +400 m³ (+37 %) | +490 m³ (+45 %) | +30 m³ (+3 %) |
| 60 mm | 9.780 m³ | +680 m³ (+7 %) | +760 m³ (+8 %) | +70 m³ (+1 %) |
| 100 mm | 45.080 m³ | +1.110 m³ (+2,5 %) | +1.170 m³ (+2,6 %) | +150 m³ (+0,3 %) |
| 255 mm | 279.240 m³ | +1.980 m³ (+0,7 %) | +1.970 m³ (+0,7 %) | +360 m³ (+0,1 %) |

| Lluvia | Pinar, barranco C-1 | Obra actual | Construido |
|---|---|---|---|
| 40 mm | 14 m³ | +78 m³ (×6,5) | +35 m³ (×3,5) |
| 100 mm | 579 m³ | +213 m³ (+37 %) | +81 m³ (+14 %) |
| 255 mm | 3.589 m³ | +379 m³ (+11 %) | +133 m³ (+4 %) |

- «Obra actual»: calles asfaltadas y el resto de lo alterado (Sentinel-2) como tierra compactada. «Construido»: calles,
  edificios y todo lo que no es jardín, impermeable. En C-1, «construido» supone recuperar la vegetación fuera de las calles.
- Los umbrales del jardín, la tierra y el asfalto y la retención de los SUDS son SUPUESTOS. El documento ambiental
  recomienda SUDS pero no da dimensiones: no consta que existan.
- Es volumen, no caudal punta ni calado. No incluye drenaje construido, desvíos por las calles nuevas ni arrastres.

## Estado de las prioridades

| | Acción | Estado |
|---|---|---|
| P0 | Documento ambiental de marzo de 2024 | No localizado. El público es de octubre de 2023 |
| P0 | Subsanación de octubre de 2024 | No localizada en el expediente público |
| P0 | Auditorías, actas y fotografías | No localizadas |
| P0 | Obras existentes durante Alice | Sentinel-2: vegetación intacta el 18-10-2025. Ninguna obra visible a 10 m |
| P0 | Georreferenciar la página 25 | Hecho |
| P1 | Intersectar la UA-06PO con las subcuencas | Hecho, incluidas las parcelas |
| P1 | Digitalizar pavimentos y SUDS | Hechos según proyecto. SUDS: UNKNOWN, sin plano |
| P1 | Conexiones con los cruces A y B | Trazado contrastado; tubos UNKNOWN |
| P2 | Escenarios contrafactuales de urbanización | Hecho en volumen; umbrales SUPUESTOS |

Sin verificación independiente todavía. Datos: MDT50cm-cob3 CC BY 4.0 scne.es; Copernicus Sentinel modificados
(2025-2026); plano AI-06 (octubre de 2021) del documento ambiental de la UA-06PO.
