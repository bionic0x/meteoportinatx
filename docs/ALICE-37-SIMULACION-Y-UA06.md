# ALICE-37 · Simulación del cruce y proyecto UA-06PO sobre el terreno

Estado a 25 de diciembre de 2026. **Investigación experimental**: no es un aviso, no reconstruye Alice y no predice
inundaciones. Continúa [ALICE-31](ALICE-31-RELIEVE-Y-OBRA.md).

## Simulación del cruce A según su abertura

La abertura bajo la C-733 es UNKNOWN, así que se comparan hipótesis con caudal constante. Nivel del agua junto al
puente, aguas arriba (m, referencia vertical no declarada); el tablero está a unos 17,3 m. En los huecos, el rango va del
surco más bajo a posiciones 5 y 15 m más al suroeste:

| Caudal del proyecto | Abierto | Hueco de 8 m | Hueco de 4 m | Cerrado |
|---|---|---|---|---|
| 3,71 m³/s (10 años) | 14,4 | 14,4–14,9 | 14,4–15,3 | 17,5; llega a la calzada en 72 min |
| 12,83 m³/s (100 años) | 14,6 | 14,7–15,2 | 14,8–16,6 | 17,6; en 21 min |
| 20,63 m³/s (500 años) | 14,7 | 14,9–15,4 | 15,4–17,4; en el peor caso, calzada en 34 min | 17,7; en 13 min |

- **Importan el ancho y la posición.** Con 4 m, el nivel varía hasta 2 m según dónde esté el hueco. Con 8 m, unos 0,5 m.
- Con 2 m en el surco y 12,83 m³/s, el agua supera 16,7 m y seguía subiendo a los 50 minutos.
- Cerrado, el agua pasa sobre la calzada. Es el caso límite de una obstrucción total, no una situación observada.
- Con 4 m en el surco, la malla de 1 m da 15,0 m y la de 2 m, 14,8 m. La incertidumbre numérica es de ese orden.
- El hueco no tiene techo: un cajón o tubo más bajo entraría en carga y el nivel subiría más.
- No incluye: presión bajo el tablero, pilas, arrastres, obstrucción progresiva, tubos, edificios ni marea. El lecho bajo
  el puente está interpolado.
- Validado con casos teóricos: agua en reposo, calado normal de Manning, conservación de masa, llenado y vertedero. **No** está
  validado con niveles observados. Esta tabla es posterior a la verificación independiente y no se ha vuelto a verificar.

### Testimonio local

Recogido el 25-12-2026, sin documento ni foto que lo acredite todavía:

- El puente tiene unos 26 años (hacia el año 2000). Ya existía durante Alice y en el vuelo LiDAR de 2024. En la foto de
  1989 la carretera ya cruzaba ahí, con un paso anterior de tipo UNKNOWN.
- **Durante Alice el agua pasó por debajo del puente, no por encima.**
- Bajo el tablero «quedaba mucho margen». Sin medida; compatible con unos 2 m o más, es decir, un nivel de hasta ~15,3 m.

Consecuencias, si se confirma:

- El caso «cerrado» no representa lo ocurrido, salvo que el volumen de la crecida no llegara a llenar el embalse
  (unos 17.000 m³ en el modelo).
- No permite deducir la abertura ni el caudal por separado: un caudal moderado pasa con cualquiera de los huecos probados.
- El puente no habría sido el cuello de botella de Alice. Un hueco estrecho o mal situado solo encajaría con caudales
  bajos; con caudales altos haría falta un paso amplio. La causa de los daños queda por buscar aguas abajo.
- Con la altura máxima del agua junto al puente se podría acotar la combinación de caudal y abertura.
- No garantiza el paso en otra crecida: pueden cambiar los arrastres, la vegetación y la obstrucción.

## Plano de la página 25 georreferenciado

![Proyecto UA-06PO sobre el relieve de 2024 y sobre Sentinel-2 de 2026](datos/alice31/ua06-sobre-terreno.png)

- Ajuste por semejanza con la curva de la C-733, la horquilla de Ses Formigues y la superficie impresa de la zona verde.
  Precisión estimada: 5–10 m.
- Contraste independiente: el 100 % de los 66 píxeles de calle proyectada perdió vegetación entre los veranos de 2025 y
  2026. Sentinel-2 no se usó en el ajuste. La pérdida de vegetación sigue ese trazado con unos
  10 m de resolución. Con las calles desplazadas 10 m también se obtiene 94–99 % (67 % hacia el oeste): no prueba calles
  terminadas ni pavimento.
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

**Con el relieve de 2024, nada de esto vierte por encima del puente A: 0 m².** El margen es pequeño: la divisoria está a
unos 12 m de la salida del vial 1 a la C-733, y esa carretera baja hacia el puente. Un bordillo, una cuneta o un colector
podrían cambiarlo. Con ese relieve, afecta al cruce B, a Ses Formigues y al tramo final.

Las calles suman 6.590 m² impresos en el plano y unos 6.800 m² dibujados al georreferenciarlo.

Escorrentía añadida en el episodio respecto al pinar, por el método del número de curva:

| Lluvia | Pinar, torrente | Obra actual | Construido | Construido, con SUDS de 25 mm |
|---|---|---|---|---|
| 40 mm | 1.090 m³ | +400 m³ (+37 %) | +490 m³ (+45 %) | +90 m³ (+8 %) |
| 60 mm | 9.780 m³ | +680 m³ (+7 %) | +760 m³ (+8 %) | +360 m³ (+4 %) |
| 100 mm | 45.080 m³ | +1.110 m³ (+2,5 %) | +1.170 m³ (+2,6 %) | +770 m³ (+1,7 %) |
| 255 mm | 279.240 m³ | +1.980 m³ (+0,7 %) | +1.970 m³ (+0,7 %) | +1.570 m³ (+0,6 %) |

| Lluvia | Pinar, barranco C-1 | Obra actual | Construido |
|---|---|---|---|
| 40 mm | 14 m³ | +78 m³ (×6,5) | +35 m³ (×3,5) |
| 100 mm | 579 m³ | +213 m³ (+37 %) | +81 m³ (+14 %) |
| 255 mm | 3.589 m³ | +379 m³ (+11 %) | +133 m³ (+4 %) |

- «Obra actual»: calles asfaltadas y el resto de lo alterado (Sentinel-2) como tierra compactada. «Construido»: calles,
  edificios y todo lo que no es jardín, impermeable. En C-1, «construido» supone recuperar la vegetación fuera de las calles.
- Los umbrales del jardín, la tierra y el asfalto y la retención de los SUDS son SUPUESTOS. El documento ambiental
  recomienda SUDS pero no da dimensiones: no consta que existan.
- Con 40 mm el porcentaje depende casi por completo del umbral supuesto para el pinar.
- No comparar con ALICE-31: allí se usa el coeficiente de la 5.2-IC y aquí el número de curva.
- Es volumen, no caudal punta ni calado. No incluye drenaje construido, desvíos por las calles nuevas ni arrastres.

## Estado de las prioridades

| | Acción | Estado |
|---|---|---|
| P0 | Documento ambiental de marzo de 2024 | No localizado. El público es de octubre de 2023 |
| P0 | Subsanación de octubre de 2024 | No localizada en el expediente público |
| P0 | Auditorías, actas y fotografías | No localizadas |
| P0 | Obras existentes durante Alice | Sentinel-2: vegetación intacta el 18-10-2025. Solo descarta un desbroce amplio |
| P0 | Georreferenciar la página 25 | Hecho |
| P1 | Intersectar la UA-06PO con las subcuencas | Hecho, incluidas las parcelas |
| P1 | Digitalizar pavimentos y SUDS | Hechos según proyecto. SUDS: UNKNOWN, sin plano |
| P1 | Conexiones con los cruces A y B | Trazado contrastado; tubos UNKNOWN |
| P2 | Escenarios contrafactuales de urbanización | Hecho en volumen; umbrales SUPUESTOS |

Verificación independiente del 25-12-2026: confirma flujo, fechas, encaje y repartos; refutó la conclusión inicial sobre el
hueco de 4 m y la retención de los SUDS, ya corregidas. Datos: MDT50cm-cob3 CC BY 4.0 scne.es; Copernicus Sentinel modificados
(2025-2026); plano AI-06 (octubre de 2021) del documento ambiental de la UA-06PO.
