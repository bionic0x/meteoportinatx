# Previsión experimental a 10 días · emisión 2026-12-08 21:18 UTC (congelada)

**Periodo:** 8–17 de diciembre de 2026. **Lectura centrada en:** Font-Romeu, Masella y Grandvalira. `prevision.json` incluye las nueve estaciones.

**Experimental, en sombra.** No es un aviso oficial ni sustituye a Météo-France, AEMET, Meteocat ni al SMA de Andorra. Las probabilidades son frecuencias del ensemble, no probabilidades calibradas. No contiene órdenes operativas.

- **Motor:** `scripts/f3_prevision10d.py` tras el arreglo «UNKNOWN no es cero» (PR #141). Una cota sin perfil sale como `"UNKNOWN"`, y con cobertura parcial se publica `cobertura_perfil`.
- **Datos:** Open-Meteo.
  - Previsión principal: ECMWF IFS ENS 0,25°, 51 miembros.
  - Contraste de precipitación: GEFS (31 miembros) e ICON-EU-EPS (40 miembros; horizonte de ~5,5 días según el docstring del motor, no medido en este JSON).
- **Integridad:**
  - SHA-256 de las respuestas: `89fccccf40465c3a…`.
  - SHA-256 de `prevision.json`: `cf309f45…bc34176`.
- **Equipo:**
  - Lectura del meteorólogo (`meteo-convective-nowcasting-analyst`): `informes/meteorologia.md`.
  - Desafío independiente frente a una previsión externa (`strategic-red-team`): `informes/desafio-externo.md`.
  - La previsión externa la pegó el usuario y procede de otro asistente sin acceso al repo. Está resumida en `informes/prevision-externa-resumen.md`.
  - Las cifras clave de ambos informes se han comprobado de nuevo contra el JSON.

## Lectura consolidada

### Fases del periodo (viento en 700 hPa, unos 3.000 m)

| Días | Régimen | Font-Romeu: mediana del máximo diario (frecuencia ≥ 60 km/h) |
|---|---|---|
| 8 | Norte-noreste débil | 47 km/h (0 %) |
| 9–10 | Norte fuerte | 68–69 km/h (86–96 %) |
| **11** | **Pico de norte-noroeste** | **94 km/h (100 %)** |
| 12 | Sigue fuerte | 70 km/h (75 %) |
| 13 | Afloja | 49 km/h (29 %) |
| 14 | Segundo pulso de norte-noroeste | 84 km/h (76 %) |
| 15 | Todavía de norte, más flojo | 58 km/h (47 %) |
| 16–17 | Rola al oeste-noroeste | 39–49 km/h |

En Grandvalira y Masella el patrón es el mismo, con cifras parecidas. Rachas a 10 m sobre la superficie del modelo, p90: Grandvalira 89–97 km/h (días 11, 12 y 14); Masella 97 km/h (día 12). Son máximos del día, no de la noche.

### Nieve natural (cota inferior: `cobertura_perfil` 0,99)

| Estación y cota | Día 11, p10/p50/p90 en cm | Día 14, p50/p90 en cm | 10 días, p10/p50/p90 en cm | Frecuencia ≥ 10 cm en 10 días |
|---|---|---|---|---|
| Font-Romeu 2.000 m | 0,8 / 2,4 / 5,1 | 0,8 / 6,8 | 3,0 / 5,7 / 13,3 | 18 % |
| Font-Romeu 2.600 m | 2,4 / 5,3 / 9,9 | 1,1 / 8,6 | 4,8 / 11,0 / 21,0 | 53 % |
| Grandvalira 2.300 m | 2,2 / 5,0 / 8,2 | 1,0 / 8,8 | 4,9 / 9,0 / 20,9 | 47 % |
| Grandvalira 2.600 m | 2,8 / 6,2 / 11,5 | 1,2 / 9,8 | 5,9 / 11,9 / 23,1 | 59 % |
| Masella 2.000–2.600 m | p50 ≤ 0,4 | p90 ≤ 1,4 | p50 0,6–1,5; p90 ≤ 4,8 | 2 % |

- **Episodios:** la nevada principal es la del 11. La del 14 es muy dispersa: la mediana ronda 1 cm, pero el p90 llega a 7–10 cm.
- **Masella:** queda a sotavento y prácticamente seca.
- **Lluvia:** solo el 12 % de los miembros dan lluvia ≥ 2 mm, en Font-Romeu a 2.000 m el día 11.
- **Precipitación en 10 días, mediana:** GEFS da un 25–33 % menos que ECMWF (Font-Romeu 7,4 frente a 11,0 mm; Grandvalira 8,8 frente a 12,0 mm). Si acierta GEFS, la nieve está sobrestimada.

### Ventanas de innivación (noches con al menos 4 h de Tw ≤ −2 °C)

**Font-Romeu y Grandvalira:** los dos motores coinciden.
- A 2.300 m, las noches 8 a 14 son válidas en el 94–100 % de los miembros.
- En Font-Romeu a 2.000 m, en el 71–100 %. Las noches más flojas son la del 11 (72 %), la del 13 (80 %) y la del 15 (71 %).
- La noche 15 es la más incierta a 2.300 m: 69–79 % con el motor de perfil, frente a 90–94 % con el de gradiente fijo.

**Masella: los dos motores se contradicen; no se promedian.**
- A 2.000 m:
  - Motor de perfil: 0 % (noche 9) y 4 % (noche 10); el resto de noches, entre 17 y 65 %.
  - Gradiente fijo: 96–100 % todas las noches.
- A 2.300 m, perfil 27–100 % frente a gradiente fijo 100 %.
- Causa probable: la celda del modelo está a 1.250 m y su aire frío a 2 m se extrapola hacia arriba con el gradiente fijo. Es un SUPUESTO.
- Qué motor acierta es UNKNOWN hasta contrastarlo con observación.

**El viento como límite:** las noches frías coinciden con el viento más fuerte. Si ese viento frena la producción es UNKNOWN. El motor no modela umbrales de viento de los cañones.

### Contraste con la previsión externa (detalle en `informes/desafio-externo.md`)

**El desacuerdo de fondo es el régimen de viento.**
- Esta emisión ve flujo de norte fuerte del 9 al 15.
- La externa ve un anticiclón con un episodio débil el 11–12.

**Lo que esta emisión contradice:**
- El anticiclón del 9–10 y el «flujo débil».
- Los 20–25 mm en dos días: nuestro p90 en diez días es de 20–23 mm.
- Los 0–2 cm de Font-Romeu: aquí incluso el p10 a 2.000 m supera los 2 cm.
- La estabilidad desde el 13: el 14 es ventoso y con nieve débil, y los grados-hora sobre 0 °C suben desde el 15.
- La «producción parada por humedad» el 11–12: la Tw ya incluye la humedad, y a 2.300–2.600 m el 98–100 % de los miembros tiene ventanas de al menos 4 h con Tw ≤ −2 °C.

**Lo que respalda:** la vertiente sur casi seca y los 1–4 cm de Masella.

**Lo que no puede evaluar (UNKNOWN):**
- Temperaturas en altura y en superficie.
- Soldeu, Encamp y Grandvalira a 2.000 m.
- Los volúmenes de producción, que se apoyan en capacidades sin verificar.

**Dónde podría fallar este motor y acertar la externa (SUPUESTO):**
- **Resolución de 0,25°:** Font-Romeu comparte celda con Les Angles y Formiguères.
- **Sin realce orográfico:** podría quedarse corto en el Pas de la Casa, abierto al norte.
- **Cubeta fría:** el motor no resuelve la del Pla de Masella.
- **Estabilidad:** la medida 850–700 hPa no ve inversiones junto al suelo.

## Qué no publicar en ninguno de los dos sentidos
- Volúmenes de nieve producida.
- «Producción posible» o «parada».
- Mínimas concretas.
- Centímetros en pista.
- Masella a 1.700–2.000 m: ni como ventana segura ni como imposible.
- Soldeu, Encamp y Grandvalira a 2.000 m.

## Límites
- **Cotas UNKNOWN (bajo la superficie del modelo):** Font-Romeu 1.700 m (celda a 1.827 m); Grandvalira 1.700 y 2.000 m (celda a 2.101 m).
- **Miembros válidos:** 51 hasta la noche 10; después entre 48 y 51 según noche y cota (mínimo 48, la noche 15).
- **Noche del 17:** no se publica, le faltan horas.
- **Dispersión:** la del viento en 700 hPa (p90 − p50) crece de 2 km/h el día 8 a 36 km/h el día 15.
- **Confianza:**
  - Alta: fases y frío de las noches 8–13.
  - Media: nieve del día 11.
  - Baja: nieve del 14 y noches 15–16.
- **Lo que no cubre:** temperatura del aire, nubosidad, viento medio, estado del manto y aludes.

## Verificación pendiente
- **Viento del 9 al 11 y del 14:** estaciones de cumbre y radiosondeos de Barcelona o Toulouse. Si se observa un régimen anticiclónico con viento flojo, esta emisión falla en lo esencial.
- **Nieve del 11–12 entre 2.300 y 2.600 m:** si cae menos de unos 2 cm de nieve nueva, falla el p10.
- **Masella, amaneceres del 10, 11 y 14:** temperatura y humedad de las estaciones XEMA de la Cerdanya y de los sensores de pista a varias cotas. Antes hay que verificar los identificadores de las estaciones.
- **Reemisión:** recomendada el 10 de diciembre.
