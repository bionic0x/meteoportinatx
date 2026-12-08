# Red team · emisión 20261208T2118Z frente a la previsión externa

Experimental, no es aviso oficial. `E.x` = `estaciones.x`; `cZ` = `cotas.Z`. Cifras OBSERVADAS en el JSON; probabilidades sin calibrar.

**Contradicción principal (información pendiente):** el régimen de viento. Nosotros: norte fuerte del 9 al 15. Externa: anticiclón con un episodio débil el 11–12. De esto depende la helada radiativa, la cubeta fría y la nieve.

## 1. Veredictos

| # | Afirmación externa | Veredicto | Evidencia |
|---|---|---|---|
| A1 | Anticiclón el 9 y el 10 | Contradice (P1) | Font-Romeu `viento.12-09/10`: p50 68 y 69 km/h a 700 hPa; ≥ 60 km/h en el 96 % y el 86 % de los miembros |
| A2 | Flujo «débil» el 11 y el 12 | Contradice (P1) | El 11: p50 93 km/h (Font-Romeu) y 91 km/h (Grandvalira) |
| A3 | 20–25 mm en la vertiente norte | Contradice (P1) | `precip_10d…ecmwf_ens`: Grandvalira [5.6, 12, 23.3], Font-Romeu [4.6, 11, 19.7]. Eso es en 10 días, no en 2 |
| A4 | Seco en la vertiente sur | Respalda | Masella [0, 1.6, 4.0] |
| A6 | Cota de nieve 1.800–2.100 m | Parcial | `E.font-romeu.c2000.diario.12-11.p_lluvia_ge2mm` = 0,12 |
| A7 | Estable del 13 al 15 | Contradice (P1) | El 14: viento p50 84 km/h; nieve p90 de 7 a 10 cm. El calentamiento empieza el 15, no el 14 (grados-hora) |
| A8 | Font-Romeu 0–2 cm | Contradice (P1) | `E.font-romeu.c2000.nieve_10d…` = [3.0, 5.7, 13.3]: hasta el p10 pasa de 2 cm |
| A5 | T500/T850; mínimas −2…−4 °C; viento flojo en superficie | UNKNOWN | No hay claves; solo publicamos rachas (p50 44 km/h el 11) |
| A11 | Pas de la Casa y Grau Roig: 10–20 cm | Contradice parcialmente (P1) | `E.grandvalira.c2300.diario.12-11` p90 8,2 cm; 10 días [4.9, 9.0, 20.9]. A 2.000 m es UNKNOWN (superficie del modelo a 2.101 m) |
| A12 | Soldeu y Encamp: 3–8 cm | UNKNOWN | No hay punto propio; la celda es la de Porté-Puymorens |
| A13 | Noches 9, 10 y 13 con Tw −5,5…−7 °C | Parcial; magnitud UNKNOWN | `c2300.ventanas_noche`, Tw ≤ −4 °C: 1,0 / 0,75 / 0,86 |
| A14 | Parada el 11 y el 12 por HR > 80 % | El mecanismo contradice (P1) | Tw ≤ −2 °C en el 98 % y el 100 % de los miembros (la Tw ya incluye la humedad). El freno plausible es el viento: rachas p50 de 65–67 km/h, que no se modelan como parada |
| A15 | El 14 y el 15, marginal por debajo de 2.300 m | Contradice parcialmente | `c2300`, Tw ≤ −2 °C: 0,94 y 0,79 |
| A16 | Masella 1–4 cm | Respalda, cerca del p90 | `c2000` [0, 0.6, 3.1]; `c2300` [0, 1.1, 4.6] |
| A17 | Masella, noches 9, 10 y 13 con Tw −3,5…−5,5 °C | Los motores se contradicen (P0) | `E.masella.c2000`: perfil 0 / 0,04 / 0,22; `gradiente_fijo` 1,0 en las tres. La externa coincide con el gradiente fijo |
| A18 | Base a 1.600 m, marginal | UNKNOWN | `c1700`: perfil 0–0,17 (0 las noches 9, 10 y 13); gradiente fijo 0,92–1,0 |
| A19 | Volúmenes en m³ | No evaluable (P0) | No hay claves; las capacidades no están verificadas |

## 2. Dónde puede fallar nuestro motor (SUPUESTO, con mecanismo)

- **0,25°:** Font-Romeu = Les Angles = Formiguères (celda a 1.827 m). Font-Romeu está a sotavento del norte: A8 podría ser cierta allí. Grandvalira = Porté-Puymorens.
- **Sin realce orográfico:** todas las cotas usan la precipitación de la celda (`pr*slr(tw)`). El Pas de la Casa, abierto al norte, puede recibir más (A11).
- **Cubeta de Masella:** los sesgos son opuestos y no se promedian. El perfil interpola aire libre y sale templado; el gradiente fijo parte del valle a 1.250 m y sale frío.
- **`estabilidad_noche` mide 850–700 hPa,** no la inversión en superficie.
- **Sin calibrar:** la relación nieve/agua (5–12). El umbral de 4 h es binario.

**Especulación, sin evidencia:** que la externa use mesoescala o datos más recientes.

**Robusto:** el viento a 700 hPa en los 51 miembros; GEFS coincide en la precipitación.

## 3. Qué no publicar en ningún sentido

- Volúmenes en m³.
- «Se puede producir» o «producción parada».
- Mínimas o Tw concretas.
- Soldeu/Encamp y Grandvalira a 2.000 m.
- Masella a 1.700–2.000 m como ventana segura o como imposible.
- Nieve en la pista de Font-Romeu.

## 4. Qué lo resolvería

| Contradicción | Observación | Cuándo |
|---|---|---|
| A1, A2, A7 | Viento en estaciones de cumbre (XEMA, SMA, Météo-France) y radiosondeo de Barcelona o Toulouse | Del 9 al 11 y el 14 |
| A17, A18 | T y HR en XEMA de la Cerdanya (valle y altura) frente a sensores de pista a 1.600, 2.000 y 2.500 m; calcular la Tw | Amaneceres del 10, 11 y 14 |
| A8 | Altura de nieve en pista y en Nivôse (Capcir–Cerdagne) | Del 12 al 13 |
| A11, A12 | Nivología de Andorra y altura de nieve en dos cotas | Del 12 al 13 y del 15 al 16 |
| A14 | Horas de producción, si el operador las comparte | Después del 12 |

Identificadores de estación: UNKNOWN, verificarlos.

**Retiro las objeciones si:** rachas en cumbre < 40 km/h del 9 al 11, o ≥ 20 mm en el Pas de la Casa el 11–12.

**Recomendación:** escalonar y reemitir el día 10. El dueño del riesgo residual es el usuario.
