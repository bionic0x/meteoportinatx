# Previsión experimental a 10 días · emisión 2026-12-09 16:48 UTC (congelada)

**Periodo:** 9–18 de diciembre de 2026. **Lectura centrada en:** Font-Romeu, Masella y Grandvalira. `prevision.json` incluye las nueve estaciones. Actualiza la emisión del 8 de diciembre (`../20261208T2118Z/`).

**Experimental, en sombra.** No es un aviso oficial ni sustituye a Météo-France, AEMET, Meteocat ni al SMA de Andorra. Las probabilidades son frecuencias del ensemble, no probabilidades calibradas. No contiene órdenes operativas.

- **Motor:** `scripts/f3_prevision10d.py`, sin cambios desde el arreglo «UNKNOWN no es cero» (PR #141).
- **Datos:** Open-Meteo. ECMWF IFS ENS 0,25° (51 miembros); contraste de precipitación con GEFS e ICON-EU-EPS.
- **Integridad:**
  - SHA-256 de `prevision.json`: `2755ca85…a09d3e70`.
  - SHA-256 de las respuestas: `31d440ee4749b497…` (clave `sha256_respuestas`).
- **Equipo:** el meteorólogo (`meteo-convective-nowcasting-analyst`) compara las dos emisiones en `informes/meteorologia-comparativa.md`. Sus cifras clave se han comprobado de nuevo contra los dos JSON.
- **Hora de emisión:** el día 9 ya estaba en curso a las 16:48 UTC. Si sus cifras incluyen las horas ya pasadas es UNKNOWN: léelo con cautela.

## Lo que cambia respecto a la emisión del 8 de diciembre

Con dos emisiones seguidas **no hay tendencia**. Un cambio de 10 puntos o menos en una frecuencia con 51 miembros puede ser ruido de ensemble (SUPUESTO: error muestral de unos ±7 puntos, no medido).

| Aspecto | Emisión del 8 | Emisión del 9 | Lectura |
|---|---|---|---|
| Régimen | Norte fuerte 9–12, pico el 11, pulso el 14 | Igual; el giro al oeste-noroeste llega el 16, algo más marcado (dirección del 16: de 297° a 269°) | **Se mantiene** |
| Viento a ~3.000 m el 11 (Font-Romeu, mediana) | 93,5 km/h | 91,3 km/h | Sin cambio |
| Frecuencia ≥ 60 km/h el 10 y el 14 (Font-Romeu) | 86 % y 76 % | 65 % y 59 % | Más flojo; posible señal, no tendencia |
| Frecuencia ≥ 60 km/h el 12 | Font-Romeu 75 %; Grandvalira 65 %; Masella 51 % | 88 %; 86 %; 76 % | Más fuerte; posible señal, no tendencia |
| Nieve del día 11 a 2.600 m (mediana) | 5,3 cm Font-Romeu; 6,2 cm Grandvalira | 5,1 cm Font-Romeu; 5,1 cm Grandvalira | **Casi idéntica** |
| Nieve del día 14 | Mediana ~1 cm, p90 7–10 cm | Mediana ~0 cm, p90 6–10 cm | Muy dispersa; ruido |
| Noches de innivación 12, 14 y 15 | La mayoría válidas (la 15, entre 69 % y 79 % a 2.300 m) | Más débiles (ver abajo) | Probable señal de esta emisión |
| Precipitación a 10 días (mediana ECMWF) | Font-Romeu 11,0 mm; Grandvalira 12,0 mm | 12,3 mm; 15,2 mm | **No comparable**: la ventana pasa de 8–17 a 9–18 (pierde el 8, casi seco, y gana el 18) |
| Precipitación a 10 días (mediana GEFS) | 7,4 mm; 8,8 mm | 8,1 mm; 8,8 mm | GEFS queda un 34 % y un 42 % por debajo de ECMWF (antes, 33 % y 27 %) |

**Cuidado con la nieve a 10 días: no es comparable.** La emisión nueva incluye el día 18, que la anterior no tenía (Font-Romeu a 2.300 m: mediana 1,6 cm, p90 11,8 cm; Grandvalira a 2.600 m: 1,7 y 14,4 cm). Los totales a 10 días suben por el día 18 y por el 17 (p90 de Font-Romeu a 2.600 m: de 2,2 a 5,3 cm), no por la nevada del 11 ni por la del 14: la mediana del 14 incluso baja (Font-Romeu a 2.600 m, de 1,1 a 0,1 cm).

## Lectura de la emisión

### Fases (viento en 700 hPa, unos 3.000 m)
- **9–10:** norte fuerte. Font-Romeu, mediana del máximo diario de 62–65 km/h.
- **11:** pico, 91 km/h en Font-Romeu y 87 km/h en Grandvalira; frecuencia ≥ 60 km/h del 98 % y el 96 %.
- **12:** sigue fuerte, 76 km/h.
- **13:** afloja, 56 km/h.
- **14:** segundo pulso, 76 km/h.
- **15:** más flojo y todavía de norte, 50 km/h.
- **16–17:** gira al oeste-noroeste (dirección media 269–287°) y se debilita.
- **18:** repunta: mediana de 68 km/h y frecuencia ≥ 60 km/h del 61 % en Font-Romeu. Es el último día del horizonte y el más incierto.

Rachas a 10 m sobre la superficie del modelo, p90: Grandvalira 85 km/h el 11 y 98 km/h el 14. En la emisión del 8 el p90 del 12 era 97 km/h y ahora es 65 km/h. En Masella, el 12, pasa de 97 a 40 km/h. Son máximos del día, no de la noche.

### Nieve natural (cota inferior: `cobertura_perfil` 0,99)

| Estación y cota | Día 11, mediana / p90 (cm) | Día 14, mediana / p90 (cm) | 10 días, p10 / p50 / p90 (cm) | Frecuencia ≥ 10 cm en el periodo |
|---|---|---|---|---|
| Font-Romeu 2.000 m | 3,4 / 5,0 | 0,0 / 6,1 | 3,4 / 7,8 / 22,5 | 39 % |
| Font-Romeu 2.600 m | 5,1 / 7,8 | 0,1 / 8,7 | 5,6 / 13,4 / 30,8 | 63 % |
| Grandvalira 2.300 m | 4,4 / 7,2 | 0,0 / 10,1 | 5,6 / 14,1 / 30,5 | 67 % |
| Grandvalira 2.600 m | 5,1 / 8,5 | 0,0 / 10,2 | 6,6 / 16,1 / 34,5 | 73 % |
| Masella 2.000 m | ≤ 0,1 / 0,5 | 0,0 / 1,1 | 0,1 / 1,3 / 6,0 | 4 % |
| Masella 2.300 m | ≤ 0,1 / 0,7 | 0,0 / 1,6 | 0,1 / 2,0 / 8,5 | 8 % |

- **Episodios:** la nevada principal sigue siendo la del 11. La del 14 es muy dispersa. Al final, el 17 y el 18 aparece una señal débil: el día 17, el p90 va de 4,0 a 6,6 cm entre las dos estaciones del norte.
- **Masella:** a sotavento y prácticamente seca.
- **Cotas UNKNOWN (no cero):** Font-Romeu a 1.700 m (celda del modelo a 1.827 m) y Grandvalira a 1.700 y 2.000 m (celda a 2.101 m).

### Ventanas de innivación (noches con al menos 4 h de Tw ≤ −2 °C)

Cada fila indica la fracción de miembros con ventana válida, con el motor de perfil y, entre paréntesis, con el de gradiente fijo.

| Noche | Font-Romeu 2.000 m | Font-Romeu 2.300 m | Grandvalira 2.300 m |
|---|---|---|---|
| 9, 10 | 100 % (100 %) | 100 % (100 %) | 100 % (100 %) |
| 11 | 65 % (67 %) | 100 % (100 %) | 100 % (100 %) |
| 12 | 37 % (51 %) | 80 % (96 %) | 84 % (88 %) |
| 13 | 71 % (75 %) | 100 % (100 %) | 100 % (100 %) |
| 14 | 63 % (82 %) | 69 % (96 %) | 82 % (92 %) |
| 15 | 40 % (62 %) | 46 % (92 %) | 69 % (88 %) |
| 16, 17 | 80–90 % (88–92 %) | 92–98 % (100 %) | 98 % (98–100 %) |

- **Qué se debilita:** las noches 12, 14 y 15, sobre todo a 2.000 m en Font-Romeu (noche 12: del 96 % al 37 %), donde los dos motores van en el mismo sentido. Es probable señal de esta emisión, sin tendencia confirmada.
- **A 2.300 m en Font-Romeu**, el motor de perfil da menos noches válidas que el de gradiente fijo el 14 y el 15 (69 % frente a 96 %; 46 % frente a 92 %). Aquí los dos motores no coinciden: no se promedian.
- **Frío al final del periodo:** las noches 16 y 17 recuperan el frío.

**Masella: los dos motores se contradicen; no se promedian.**
- A 2.000 m, el motor de perfil da 0–63 % de noches válidas y el de gradiente fijo, 94–100 %.
- A 2.300 m, el de perfil da 100 % las noches 10 y 13, pero 39 % la 12, 8 % la 14 y 4 % la 15. El de gradiente fijo da 98–100 %.
- Qué motor acierta es UNKNOWN hasta contrastarlo con observación. Causa probable: la celda a 1.250 m con un aire frío a 2 m que el gradiente fijo extrapola hacia arriba (SUPUESTO).

## Qué no puede concluirse
- **Tendencia** entre emisiones.
- **Temperaturas del aire**, capacidades o volúmenes de producción: el JSON no los trae.
- **El efecto del viento sobre los cañones:** el motor no lo modela.
- **Qué modelo acierta:** GEFS o ECMWF.
- **Nieve en pista.**
- **Fiabilidad después del 14:** la dispersión del viento a 700 hPa (p90 − p50) ronda 35–43 km/h el 14, 15, 17 y 18 en Font-Romeu y Grandvalira, y llega a 47 km/h en Masella el 18.

## Verificación pendiente
- **Nieve del 11–12 entre 2.300 y 2.600 m:** si cae menos de unos 2 cm de nieve nueva, falla el p10. Es la misma prueba que dejó escrita la emisión del 8.
- **Viento del 10 al 14:** estaciones de cumbre y radiosondeos. Hoy esta emisión es más suave el 10 y el 14 que la del 8.
- **Masella, amaneceres del 12, 14 y 15:** temperatura y humedad en las estaciones XEMA de la Cerdanya y en sensores de pista. Verificar antes los identificadores de las estaciones.
- **Reemisión:** recomendada hacia el 12 de diciembre, tras la nevada del 11.
