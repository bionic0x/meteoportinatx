# Lectura comparada: emisión 9 dic 16:48 UTC (17:48 local) frente a 8 dic 21:18 UTC

Experimental, en sombra. No es aviso oficial (AEMET, Météo-France, Meteocat, SMA mandan). Frecuencias del ensemble (ECMWF ENS, 51 miembros), no probabilidades calibradas. Sin órdenes operativas. Abreviatura: `E.<est>` = `estaciones.<est>`; N = nueva, A = anterior. Marcas: [O] observado en el JSON, [S] supuesto, [U] UNKNOWN.

Ojo con las ventanas: la nueva cubre 9–18 dic (noches 9–17) y la anterior 8–17 (noches 8–16). La noche N va de las 17 UTC del día N a las 09 UTC del N+1. Día 9: la emisión sale a las 16:48 UTC, así que parte del día ya pasó. [U] si `viento`/`diario` del 9 incluyen horas pasadas; el 9 es casi todo cero de nieve y poco informativo. La noche 9 sí es futura.

## 1. Cambios y continuidad

**Fases por viento a 700 hPa (`E.*.viento`).** [O] Se mantienen: norte fuerte 9–12, pico el 11, afloja el 13, segundo pulso el 14, oeste-noroeste desde el 16 (`direccion700_media` 269–270°).
- Pico del 11: Font-Romeu 93,5→91,3 km/h (p50 del máximo), frecuencia ≥60 km/h 1,00→0,98. Grandvalira 91,1→87,2. Masella 84,7→83,8.
- Más débil el 10: Font-Romeu `p_viento700_ge60kmh` 0,86→0,65; Masella 0,51→0,04. El 14 también baja: Font-Romeu 0,76→0,59, p50 84→76 km/h.
- Más fuerte el 12: Font-Romeu 69,6→75,7 km/h; Grandvalira 67,8→75,3.
- El 16 pasa a calma relativa (Font-Romeu `p_viento700_ge60kmh` 0,22→0,02). Nuevo día 18: p50 68, p90 105 km/h (Font-Romeu), dirección 293°.
- Rachas a 10 m (`racha10m_max_kmh_p50_p90_superficie_modelo`): el 11 casi igual (Grandvalira p90 89→85); el 12 baja con fuerza (Grandvalira p90 97→65; Masella 97→40). El 14 se mantiene alto (Grandvalira p90 96,5→97,6). Son máximos del día, no de la noche.

**Nieve del día 11 por cota (`diario.2026-12-11.nieve_cm_p10_p50_p90`).** [O] Se mantiene.
- Font-Romeu 2.000 m: 0,8/2,4/5,1 → 1,5/3,4/5,0. `p_lluvia_ge2mm` 0,12→0.
- Font-Romeu 2.300 m: p50 4,2→4,5; 2.600 m: 5,3→5,1.
- Grandvalira 2.300 m: 5,0→4,4; 2.600 m: 6,2→5,1 (`p_nieve_ge5cm` 0,61→0,55).
- Masella: sigue casi seca (p50 ≤0,2).

**Nieve del día 14.** [O] Cambia la mediana, no la cola. Font-Romeu 2.300 m: p50 1,1→0,1, p90 7,4→8,1, `p_nieve_ge5cm` 0,25→0,18. Grandvalira 2.300 m: p50 1,0→0,0, p90 8,8→10,1. Sigue siendo un episodio de pocos miembros con mucho.

**Nieve a 10 días y ≥10 cm (`nieve_10d_cm_p10_p50_p90`, `p_nieve_10d_ge10cm`).** [O] Sube en todas las cotas válidas.
- Font-Romeu: 2.000 m, 5,7→7,8 cm, ≥10 cm 0,18→0,39; 2.300 m, 8,6→11,3, 0,39→0,55; 2.600 m, 11,0→13,4, 0,53→0,63.
- Grandvalira: 2.300 m, 9,0→14,1, 0,47→0,67; 2.600 m, 11,9→16,1, 0,59→0,73. ≥30 cm a 2.600 m: 0,02→0,22.
- Masella: 2.000 m, 0,6→1,3, ≥10 cm 0,02→0,04; 2.300 m, 1,1→2,0, 0,02→0,08.
- Causa principal [O]: el nuevo día 18 aporta en Font-Romeu 2.300 m p50 1,6 y p90 11,8 (`p_nieve_ge5cm` 0,25); el 17 pasa de p90 2,1 a 5,1. Los días 9–16 apenas cambian. Es decir, el aumento viene del último tramo del horizonte, no del episodio del 11.

**Precipitación a 10 días (`precip_10d_mm_p10_p50_p90`).** [O]
- Font-Romeu: ECMWF p50 11,0→12,3 (p90 19,7→28,6); GEFS 7,4→8,1; ICON 3,1→4,5.
- Grandvalira: ECMWF 12,0→15,2; GEFS 8,8→8,8; ICON 5,7→7,8.
- Masella: ECMWF 1,6→2,4; GEFS 1,1→1,3.
- GEFS sigue por debajo de ECMWF: un 34 % menos en Font-Romeu (antes 33 %), un 42 % menos en Grandvalira (antes 27 %). ICON cubre solo ~5,5 días (sin medir aquí), así que no es comparable en periodo. No hay consenso entre modelos.

**Ventanas de innivación (≥4 h seguidas de Tw ≤ −2 °C), `ventanas_noche.<día>.p_ventana_tw-2` (motor de perfil) y `..._gradiente_fijo`.** [O]
- Noches 9–11 siguen con casi todos los miembros en 2.300–2.600 m. Cambian las noches 12, 14 y 15 (se citan con el motor de perfil):
  - Font-Romeu 2.000 m: noche 12, 0,96→0,37; noche 15, 0,71→0,40. Con gradiente fijo: 0,96→0,51 y 0,79→0,62.
  - Font-Romeu 2.300 m: noche 14, 0,96→0,69; noche 15, 0,69→0,46 (gradiente fijo ≈0,92–0,96, sin cambio). 2.600 m: noche 14, 0,94→0,63; noche 15, 0,71→0,48.
  - Grandvalira 2.300 m: noche 15, 0,79→0,69; noche 12, 1,00→0,84. 2.600 m: noche 14, 0,96→0,80.
- **Masella, dos motores contradictorios, no se promedian.**
  - 2.000 m: perfil 0,00/0,00/0,63/0,02/0,10/0,04/0,02/0,22/0,37 (noches 9–17); gradiente fijo 0,94–1,00 todas.
  - 2.300 m: perfil 0,94/1,00/0,92/0,39/1,00/0,08/0,04/0,53/0,80; gradiente fijo ≥0,98 todas.
  - 1.700 m: perfil 0,00 hasta la noche 15; gradiente fijo 0,69–1,00.
  - [S] La causa sería la extrapolación del aire frío de la celda a 1.250 m. [U] cuál motor acierta.
- Cambio específico: Masella 2.000 m, noche 11, perfil 0,37→0,63 (49 miembros), pero 2.300 m, noche 12, 0,82→0,39.

## 2. Lectura por estación y cota (9–18 dic)

**Font-Romeu** (celda 1.827 m). 1.700 m: [U] todo `UNKNOWN`, no es cero. 2.000 m: nevada principal el 11 (p50 3,4 cm; frecuencia ≥5 cm 0,12); ventana nocturna sólida solo las noches 9–10; noches 11–15 con 0,37–0,71 (perfil). 2.300 m: nevada del 11 p50 4,5; noches 9–13 con 0,8–1,0; noches 14–15 se debilitan (0,69/0,46). 2.600 m: p50 5,1 el 11; mismo patrón. Viento: día 11 con p50 91 km/h a 700 hPa; racha p90 55 km/h el 11 y 72 el 14 (superficie del modelo).

**Grandvalira** (celda 2.101 m). 1.700 y 2.000 m: [U] sin perfil, no es cero. 2.300 m: p50 4,4 cm el 11; noches 9–17 con ≥0,69 (mínimo noche 15); `p_nieve_10d_ge30cm` 0,12. 2.600 m: p50 5,1 cm el 11; ≥30 cm a 10 días 0,22. Rachas p90 a 10 m: 85 el 11 y 98 km/h el 14.

**Masella** (celda 1.250 m). Nieve casi nula en todas las cotas (p50 ≤0,2 cm cualquier día; 10 días ≤2,4 cm). Ventanas: ver contradicción de motores arriba. No publicar 1.700–2.000 m como segura ni imposible.

## 3. Señal frente a ruido

- Un ensemble de 51 miembros da una frecuencia con error muestral cercano a ±7 puntos [S], y los miembros varían 48–51 por noche (`miembros`: mínimo 49 en Masella noche 11, Masella 1.700 noche 11). Diferencias de ±10 puntos entre emisiones se tratan como ruido.
- **Más robusto [S, no tendencia]:** el régimen de norte fuerte 9–12 con pico el 11 (misma estructura, p50 ≈91 km/h, ≥60 km/h ≥0,94 en ambas); la nieve del 11 casi idéntica; Masella seca; las noches 9–11 frías.
- **Probable señal de esta emisión, a confirmar:** debilitamiento de las ventanas de las noches 12 y 14–15 en Font-Romeu 2.000 m y en 2.300–2.600 m de Font-Romeu y Masella (cambios de 25–50 puntos, en el mismo sentido en ambos motores en Font-Romeu 2.000 m). Aun así, son dos emisiones; no hay tendencia.
- **Ruido o artefacto de horizonte:** el salto del acumulado a 10 días (viene del día 18, último del horizonte, con p50 1,6 y p90 ≥11 cm; además p90 de precipitación ECMWF 20→29 mm). Comparar con 9–17 y no con 8–17.
- **Ruido:** pequeñas variaciones de mediana de viento, la nieve del día 14 (p50 cerca de 0, cola alta y cambiante), y todo dato de 15–18 dic (la dispersión p90−p50 del viento a 700 hPa llega a ~35 km/h el 14–15).
- Confianza [S]: media-alta en fases y frío 9–11; media en nieve del 11; baja en nieve del 14 y noches 14–17.

## 4. Qué NO puede concluirse

- Ninguna tendencia: dos emisiones consecutivas, ECMWF-ENS con los mismos datos de base.
- Temperaturas del aire, nubosidad, viento medio, estado del manto, aludes: [U], el JSON no los contiene.
- Cotas sin perfil (Font-Romeu 1.700; Grandvalira 1.700 y 2.000): [U].
- Masella en 1.700–2.300 m: no se sabe qué motor acierta.
- Ni volúmenes de producción, ni capacidades, ni "producción posible/parada", ni centímetros en pista, ni efecto del viento sobre cañones ([U]).
- Que GEFS o ECMWF sea el correcto: sin verificación contra observación, no se decide.
- Qué parte del día 9 ya ha transcurrido.
- Nada aquí es un aviso ni una instrucción; consultar AEMET, Météo-France, Meteocat y el SMA.

Verificación sugerida: viento de cumbre y radiosondeos (Barcelona/Toulouse) del 10 y 11; nieve nueva del 11 a 2.300–2.600 m; amaneceres de Masella 10–11 con sensores propios.
