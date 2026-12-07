# Previsión experimental a 10 días · emisión 2026-12-07 11:49 UTC (congelada)

**Ventana solicitada:** 7–16 de diciembre de 2026. **Referencias:** Font-Romeu (vertiente norte, Cerdagne) y Masella (vertiente sur, Cerdanya). `prevision.json` incluye también las otras siete estaciones.

**Experimental, en sombra.** No es un aviso oficial ni sustituye a AEMET, Meteocat, SMA o Météo-France. Las probabilidades son frecuencias del ensemble, no probabilidades calibradas.

- **Motor:** `scripts/f3_prevision10d.py`, sin cambios respecto a la emisión del 2026-12-03.
- **Datos:** Open-Meteo.
  - Previsión principal: ECMWF IFS ENS 0,25°, 51 miembros, 240 h.
  - Contraste de precipitación: GEFS (31 miembros) e ICON-EU-EPS (40 miembros, ~5,5 días).
- **Integridad:**
  - SHA-256 de las respuestas: `97fcf97cb8f522e1…`.
  - SHA-256 de `prevision.json`: `7318a2fb…876c1a7`.

El método y los límites generales son los de `../20261203T1926Z/README.md`.

## Lectura de la emisión

### Situación de fondo
- **7–10 dic:** prácticamente seco en las dos referencias (el 10, p90 de 0,6 cm a 2.000 m en Font-Romeu). Viento del norte en 700 hPa (unos 3.000 m) en aumento: mediana del máximo diario de 35 km/h el 7 a 64 km/h el 10 en Font-Romeu.
- **11–15 dic:** flujo de norte-noroeste fuerte y persistente. Por mediana, el 11 es el día más ventoso: mediana del máximo en 700 hPa de 93 km/h en Font-Romeu y 86 km/h en Masella; frecuencia ≥ 60 km/h del 96 % y 94 %. Por p90, el 14 es algo más alto (109 km/h en Font-Romeu y 109 km/h en Masella, frente a 105 y 102 el 11). Rachas a 10 m sobre la superficie del modelo (no en cumbre), p90: 77 km/h (Font-Romeu, 11 dic) y 97 km/h (Masella, 12 dic).
- **16 dic:** el viento afloja (mediana 36 y 34 km/h en 700 hPa), con dispersión alta (p90 74 y 71 km/h).

### Font-Romeu (celda del modelo a 1.827 m)
- **Nieve 10 días (p10/p50/p90):**
  - 2.000 m: 2,6 / 7,5 / 14,7 cm; ≥ 10 cm en el 25 % de los miembros.
  - 2.300 m: 4,0 / 9,9 / 17,6 cm; ≥ 10 cm en el 49 %.
  - 2.600 m: 4,3 / 11,4 / 19,3 cm; ≥ 10 cm en el 59 %; ≥ 30 cm en el 2 %.
  - **1.700 m: UNKNOWN.** La cota queda por debajo de la superficie del modelo. El JSON muestra 0 cm en esa cota: es un artefacto del cálculo (las horas sin perfil no suman), **no significa que no nieve**. Lo mismo vale para la lluvia y los grados-hora de esa cota: son UNKNOWN, no cero.
- **Días con nieve (2.000 m):** 11 dic (p50 2,5 cm; ≥ 5 cm en el 16 %) y 14 dic (p50 0,8 cm, p90 8,1 cm; ≥ 5 cm en el 18 %). Nevadas débiles de desbordamiento del flujo norte, no un temporal.
- **Precipitación 10 días en la celda:** ECMWF p50 10 mm (p10–p90: 4–17); GEFS p50 12 mm (6–21). Los dos ensembles coinciden. ICON-EU-EPS, que solo llega a ~5,5 días, da p50 3,3 mm (0,6–10,4) en su horizonte: no es comparable con el total a 10 días.
- **Lluvia:** ningún día con lluvia ≥ 2 mm en ningún miembro a 2.000 m.
- **Ventanas de innivación (2.000 m, ≥ 4 h con Tw ≤ −2 °C):** noches del 7 al 9: 100 %. Noche del 10: 84 %. Noches del 12 al 15: 92–96 %. Noche del 11: 76 %. Los dos motores (perfil y gradiente fijo) coinciden (diferencia ≤ 8 puntos).

### Masella (celda del modelo a 1.250 m)
- **Nieve 10 días:** casi nula en todas las cotas. A 2.000 m: p50 0,4 cm, p90 2,7 cm; ≥ 10 cm en el 0 %.
- **Precipitación 10 días:** ECMWF p50 1 mm (p90 3); GEFS p50 2 mm (p90 5). Interpretación (no medida en el JSON): sombra pluviométrica del flujo norte; la nieve que cae en Font-Romeu no cruza a la vertiente sur.
- **Ventanas de innivación: los dos motores se contradicen.**
  - **Noches del 8 al 10 (2.000 m):** motor de perfil 0–8 %; gradiente fijo 98–100 %. Interpretación, coherente con los grados-hora altos pero no medida directamente: el de perfil ve aire templado en altura; el gradiente fijo enfría desde la superficie de la celda a 1.250 m y no lo ve.
  - **Noches del 11 al 15 (2.000 m):** perfil 43–71 %; gradiente fijo 98–100 %.
  - **A 1.700 m:** perfil 0–40 %; gradiente fijo 80–100 %.
  - **No se promedian.** La celda no resuelve la cubeta fría del Pla de Masella ni el relieve real. Hace falta contrastar con observación (XEMA, sensores de pista) antes de fiarse de cualquiera de los dos.

## Límites
- **Resolución 0,25°:** Masella comparte celda con La Molina; Font-Romeu, con Les Angles y Formiguères.
- **Miembros válidos:** las noches del 14 y 15 se calculan con 47–50 miembros, no con 51 (perfiles incompletos al final del horizonte).
- **Noche del 16 dic: no calculada.** Termina el 17 a las 09 UTC, fuera del horizonte de 240 h.
- **Lo que no cubre:** temperatura en superficie por cota, nubosidad, visibilidad, estado del manto y riesgo de aludes. El viento en cresta puede superar las rachas que da el modelo en su superficie.
- **Fiabilidad decreciente:** a partir del día 5–6 (12 dic en adelante), la dispersión aumenta. Conviene reemitir.
- **Pendiente de evaluar:** esta emisión se contrastará con XEMA y con la producción observada cuando termine el periodo.
