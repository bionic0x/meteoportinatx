# ALICE-37 · Simulación del cruce y proyecto UA-06PO sobre el terreno

Estado a 25 de diciembre de 2026. **Investigación experimental**: no es un aviso, no reconstruye Alice y no predice
inundaciones. Continúa [ALICE-31](ALICE-31-RELIEVE-Y-OBRA.md).

## Resumen: tres caminos del agua en Alice

| Camino | Superficie | Daños asociados | Apoyo | Falta |
|---|---|---|---|---|
| Torrente principal | ~180 ha en el puente | Bancales, estrechamiento junto al hotel, playa | Modelo, vídeo, fotos, prensa y testimonio | Altura del agua con hora |
| Ladera del este | ~4,5 ha | Socavón de la acera (hipótesis) | Modelo, foto y testimonio | Causa, drenaje, foto fechada |
| Calle y ladera del sur | ~12 ha | Aparcamiento (hipótesis) | Modelo, vídeo y testimonio | Imbornales, tubos, recorrido real |

En el modelo, los dos últimos llegan al torrente aguas abajo del puente de la C-733. Si las hipótesis son correctas, actuar
solo sobre el puente no los evitaría. En el socavón no se descarta la erosión del torrente, así que no se concluye nada
sobre el cauce. Son conclusiones provisionales de una investigación experimental: no es un estudio de inundabilidad ni un
aviso, y no sirve para atribuir responsabilidades ni para decidir obras.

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

## Socavón de la carretera junto al antiguo parque acuático

![El sitio en 2002, 2023 y 2024, y el cruce del agua de la ladera](datos/alice31/parque-y-socavon.jpg)

- **Testimonio local:** Alice abrió un socavón en la carretera, apoyada en la duna, cerca de (371945, 4329951),
  39,10931 N 1,51892 E. El daño en la carretera se contó primero; el punto lo propuso este análisis y el testigo lo
  confirmó después. No son dos pruebas independientes del punto. También hubo daños en el tramo final y en la playa.
  Falta foto fechada.
- **Observado:** las ortofotos muestran el parque en uso en 2002, aparentemente sin uso en 2018, 2021 y 2023, y retirado
  en 2024. En la hoja LiDAR 371-4330 (vuelo del 16-04-2024) ya no hay estructuras: la retirada es anterior a Alice.
- **Relieve:** el torrente queda unos 11 m por debajo de la calzada, a unos 60 m. Junto a la calzada un talud baja unos 6 m.
- **Modelo:** por ahí cruza otro flujo, el de una ladera de 4,5 ha (4,0–4,9 con diez variaciones del relieve; 4,7 al
  llegar al torrente). El agua corre antes unos 35 m casi en llano junto a la calzada: un bordillo o una cuneta podría
  desplazar el cruce decenas de metros.
- **Hipótesis:** el agua de la ladera cayó por un talud de arena sin protección y lo descalzó. No está demostrada. Caben
  otras: tubería rota, drenaje obstruido, erosión del torrente al pie. No se conocen las cunetas ni los tubos: UNKNOWN.
- **Obra:** según el relieve de 2024, vierten a ese cruce unos 14.100 m² de calles y parcelas **proyectadas** de la UA-06PO
  (13.000–14.400 con las variaciones). Cuánto está ya alterado o asfaltado ahí es UNKNOWN. Sentinel-2 no muestra un
  desbroce amplio antes de Alice: no hay indicio de que la obra influyera en el socavón.
- **Testimonio local (25-12-2026):** tras Alice el socavón solo se rellenó. No consta drenaje nuevo; falta documento.

Agua que llegaría al cruce si toda esa superficie estuviera ya asfaltada o compactada (SUPUESTO). Entre paréntesis, rango
con un umbral del pinar de 50 a 20 mm. La última columna es la lluvia que daría entonces el mismo volumen que antes:

| Lluvia | Con pinar | Con la obra (SUPUESTO) | Lluvia equivalente |
|---|---|---|---|
| 40 mm | 23 m³ (0–151) | 265 m³ (248–352) | 13 mm (0–28) |
| 60 mm | 211 m³ (17–518) | 620 m³ (487–832) | 36 mm (12–48) |
| 80 mm | 540 m³ (146–1019) | 1093 m³ (822–1424) | 56 mm (30–67) |
| 100 mm | 972 m³ (378–1611) | 1648 m³ (1239–2088) | 75 mm (52–86) |
| 150 mm | 2356 m³ (1294–3329) | 3269 m³ (2537–3939) | 123 mm (102–134) |

El umbral central, 30,8 mm, es el del proyecto para la cuenca C-1. No consta si incluye el coeficiente corrector que su
texto menciona, y aquí se extrapola a otras cuencas: SUPUESTO. El pinar como referencia ignora las casas ya existentes.
Este análisis no evalúa la estabilidad de la carretera: eso exige una inspección técnica.

## Caudal estimado de Alice (12-10-2025)

Lluvia horaria de la estación B908X, Sant Joan de Labritja: 57,4 mm en la hora publicada como 09:00 del día 12, tras
95,6 mm entre los días 10 y 11. Es una **transcripción secundaria** (tutiempo.net), con huso horario sin documentar; [ALICE-54](ALICE-54-LLUVIA.md) infiere que es hora local.
[AEMET publica](https://www.aemet.es/en/conocermas/borrascas/2025-2026/estudios_e_impactos/alice) 70,2 mm para el día 12, igual que la serie.

| Lugar | Cálculo de referencia | Rango razonable (SUPUESTO) |
|---|---|---|
| Torrente en el puente (180 ha) | 13–14 m³/s | 3–18 m³/s |
| Ladera en el socavón (4,5 ha) | 0,5–0,8 m³/s | 0,15–1,0 m³/s |

Es una reconstrucción (`scripts/alice37_hidrograma.py`), no un aforo. El cálculo de referencia supone que el suelo no
recupera nada entre chubascos, lo que empuja el caudal al alza. Variando solo el umbral (20–50 mm), la lluvia del día 9 y
el reparto dentro de la hora sale 9–17 m³/s. El rango razonable es el que propuso el verificador al variar también la
lluvia, la respuesta de la cuenca y la recuperación del suelo. Contando solo el día 12 con suelo húmedo saldrían unos 7 m³/s.

- **Compatible con el testimonio, pero no lo prueba:** con paso abierto, cualquier caudal de 4 a 40 m³/s dejaría más de
  2 m hasta la cota de la calzada (17,3 m; la cara inferior del tablero está más baja, UNKNOWN). No valida el caudal.
- **Con toda la obra (SUPUESTO)**, la misma lluvia daría en el cruce un 34 % más de volumen (14–81 %) y un 14–17 % más de
  caudal máximo (5–43 %).

**Prensa.** [Periódico de Ibiza, 13-10-2025](https://www.periodicodeibiza.es/pitiusas/ibiza/2025/10/13/2489601/alice-deja-litros-sant-joan-ceba-los-arenales-portinatx.html):
gran socavón al ceder una acera en la entrada de la zona turística, pasarelas de s'Arenal Gros y Petit dañadas y piedras
arrastradas hasta el mar. [14-10-2025](https://www.periodicodeibiza.es/pitiusas/ibiza/2025/10/14/2490377/tiempo-ibiza-habia-visto-torrentada-asi-desde-1977.html):
los vecinos no recordaban una torrentada así desde 1977. Un representante vecinal
atribuyó el hundimiento de una acera a la circulación del agua. Que sea el del punto señalado es posible: la prensa habla
de una acera, sin ubicarla, y el testimonio, de la carretera. Los medios dan 183 mm de jueves a domingo y 65,2 mm el sábado; la serie horaria da 68,8 mm. La
diferencia se resuelve al pasar la serie de hora local a días UTC: da 65,2 mm.

## Fotos y vídeo aportados

Cuatro fotos y un vídeo de 14,7 s, sin fecha ni autor en los metadatos y probablemente de prensa. No se publican aquí por
derechos y privacidad. Que sean de Alice es testimonio de quien los aporta. Lo que muestran:

| Archivo (SHA-256, inicio) | Observado | Interpretación |
|---|---|---|
| Socavón (`2abcfe5a3f87`) | Falta un tramo de **acera** en el borde exterior de una curva. Debajo hay arena, con conductos negros al aire. En el encuadre la calzada no se ve rota | Compatible con ese tramo de la curva, mirando al sureste; no fija el punto con menos de unas decenas de metros. Apoya arena sin contener bajo la acera; no dice de dónde vino el agua |
| Pasarela (`1f12e277e8d2`) | Pasarela de madera torcida junto a un muro, con el terreno excavado bajo los apoyos | Erosión compatible con el estrechamiento junto al hotel; ubicación sin confirmar. Si es ahí, el relieve de 2024 puede no describir el fondo actual |
| Playa (`98b63f26b09f`, `78e07c108446`) | Agua embalsada, cauce abierto en la arena y un chasis con ruedas entre restos | El agua movió o rodeó objetos; origen y distancia UNKNOWN; no da caudal |
| Vídeo (`68b991641b12`) | Aparcamiento cubierto de agua marrón y, al principio, agua marrón sobre la propia calle. Detrás, bancales inundados con agua cayendo de uno a otro | Ver abajo |

**Lugar del vídeo:** desde un punto elevado junto a la calle, hacia el nordeste, sobre un aparcamiento al oeste de los
bancales. Lo propuso este análisis a partir de la ortofoto y lo confirmó quien lo aporta. En los datos de 2024 no se han
localizado la torre eléctrica ni la pantalla verde que se ven en el vídeo. Se omiten las coordenadas por privacidad.

- **Bancales del torrente:** se inundan donde lo hace el modelo. No sirve para elegir caudal: de 3,71 a 20,63 m³/s la zona
  mojada pasa de unos 2.280 a 2.670 m² y la profundidad mediana de 0,24 a 0,49 m (recuadro x 372000–372064,
  y 4329705–4329760, malla de 2 m, más de 0,1 m de agua). Tampoco se sabe si es el momento máximo.
- **Aparcamiento:** está unos 8 m por encima de esos bancales. El torrente no explica esa agua. Hay dos explicaciones, que
  el vídeo no permite separar:
  1. **Lluvia propia.** Recoge unas 0,2 ha. Sin salida, la lluvia del día 12 bastaría para unos 20 cm (SUPUESTO).
  2. **Agua de la calle (hipótesis).** La apoyan el agua sobre la calle en el vídeo y el testimonio local del 25-12-2026:
     durante Alice bajaba mucha agua por ella. No dicen cuánta.
- **Ruta en el relieve de 2024:** unas 8 ha de ladera, al sur, llegan por la C-733, cruzan un campo y alcanzan la calle;
  con lo que se suma después son unas 12 ha. Desde un punto bajo de la calle el modelo saca el agua por un solar, a unos
  10 m del borde del aparcamiento, y la lleva al torrente. Cunetas, bordillos, imbornales y obras posteriores pueden
  cambiar esa ruta: UNKNOWN.
- **¿Entra en el aparcamiento?** Sin alterar el relieve, no. Con errores supuestos de 5, 10 y 20 cm entran 7 ha o más en el
  7, 42 y 72 % de 60 pruebas cada uno, casi siempre cruzando la calle y no bajando por ella. Con errores más suaves, el total
  baja del 40 al 16 %. No es una probabilidad: el relieve no recoge bordillos ni muretes, y un murete de 50 cm lo cambia.
- **Caudal por esa vía:** 1,3–2,2 m³/s con el cálculo de referencia (12 ha) y 0,9–2,6 al variar umbral, lluvia del día 9 y
  reparto. Con la misma incertidumbre que los otros dos lugares, 0,2–2,7 m³/s (SUPUESTO). El verificador proponía 0,7–2,0,
  pero con otras superficies y recorridos.

**Verificación independiente (25-12-2026).** Reprodujo la aritmética y seis casos de la tabla del cruce, y obligó a corregir
el desnivel del torrente (decía 6–9 m), el rango del caudal (9–17), los solapes de superficie y varias frases demasiado
firmes. **Segunda verificación (25-12-2026).** Confirmó esas correcciones y obligó a rehacer la vía de la calle, que se describía mal y
con demasiada seguridad, y a rebajar la lectura de las fotos. Las cifras de las pruebas con errores del relieve son suyas.
No repitió la simulación del cruce ni la de los bancales, ni contrastó la lluvia original de AEMET. Estos últimos cambios
no se han vuelto a verificar.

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
