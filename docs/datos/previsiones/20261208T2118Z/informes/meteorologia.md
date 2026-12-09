# Lectura de la emisión 20261208T2118Z: Font-Romeu, Masella y Grandvalira

EXPERIMENTAL, no es aviso oficial ni orden operativa; frecuencias del ensemble, no probabilidades calibradas. Oficiales: Météo-France, Meteocat/AEMET, SMA (Andorra).

`emitido_utc` 2026-12-08 21:18 UTC; 51 miembros (`miembros_ecmwf`). OBSERVADO.

Superficie del modelo (`superficie_modelo_m`): Font-Romeu 1.827 m, Masella 1.250 m, Grandvalira 2.101 m. Por eso son UNKNOWN (no cero): Font-Romeu 1.700 y Grandvalira 1.700/2.000. OBSERVADO.

## 1. Fases sinópticas (`viento.<día>`, las tres celdas son coherentes)

| Fase | Días | 700 hPa: p50 (p90) km/h, dirección |
|---|---|---|
| A | 8 | Flujo débil del NNE: ~46 (49), 18–21° |
| B | 9–12 | Flujo del N–NNO, fuerte. Pico el 11: 85–94 (98–102), 334–344°. `p_viento700_ge60kmh` 0,94–1,0 |
| C | 13 | Relajación del NO: 43–49, 321–324° |
| D | 14–15 | Segundo pulso NNO el 14: 79–84 (109–111), `p_ge60` 0,73–0,76. El 15 rola al N y se debilita |
| E | 16–17 | Paso a ONO: 293–299°, 38–49 |

Tabla OBSERVADO. Advección fría del norte con sombra pluviométrica al sur de la divisoria: SUPUESTO.

## 2. Nieve natural y lluvia (`cotas.<z>.diario`, `nieve_10d_*`)

Las cifras son una cota inferior. Muchos días tienen `cobertura_perfil` entre 0,98 y 0,99, así que las horas sin perfil suman 0. OBSERVADO.

| Estación / cota | Día 11 p10/p50/p90 cm (P≥5) | Día 14 p50/p90 (P≥5) | 10 d p10/p50/p90 | P≥10 / P≥30 |
|---|---|---|---|---|
| Font-Romeu 2.000 | 0,8/2,4/5,1 (0,12) | 0,8/6,8 (0,20) | 3,0/5,7/13,3 | 0,18 / 0 |
| Font-Romeu 2.300 | 2,0/4,2/7,3 (0,29) | 1,1/7,4 (0,25) | 4,2/8,6/17,0 | 0,39 / 0 |
| Font-Romeu 2.600 | 2,4/5,3/9,9 (0,53) | 1,1/8,6 (0,25) | 4,8/11,0/21,0 | 0,53 / 0 |
| Grandvalira 2.300 | 2,2/5,0/8,2 (0,51) | 1,0/8,8 (0,24) | 4,9/9,0/20,9 | 0,47 / 0,02 |
| Grandvalira 2.600 | 2,8/6,2/11,5 (0,61) | 1,2/9,8 (0,29) | 5,9/11,9/23,1 | 0,59 / 0,02 |
| Masella 1.700–2.600 | p50 ≤0,4 | p90 ≤1,4 | p50 0–1,5, p90 ≤4,8 | 0,02 / 0 |

- El resto de días quedan en p50 ≤0,3 cm. OBSERVADO.
- **Lluvia** (`p_lluvia_ge2mm`): máx. 0,12 (Font-Romeu 2.000, día 11); resto ≤0,10. OBSERVADO.
- **Fusión** (`grados_hora_sobre0_mediana`): sube los días 15–16 en Font-Romeu 2.600 (38–50) y en Grandvalira 2.600 (30–44). Masella supera 60 a 2.000 m todos los días. OBSERVADO.

## 3. Ventanas de innivación por noche (`ventanas_noche`): los dos motores

En la tabla, Exp = motor experimental (perfil) y Fijo = gradiente fijo. Los valores son p(Tw ≤ −2) y p(Tw ≤ −4).

**Font-Romeu**
- **Los dos motores coinciden** casi siempre. OBSERVADO.
- **2.000 m:** Tw ≤ −2 en 0,71–1,0 de los miembros. Tw ≤ −4 alta las noches 8 (1,0) y 12 (0,73); baja las noches 10 (0,04) y 11 (0,18).
- **2.300 y 2.600 m:** Tw ≤ −2 entre 0,94 y 1,0, salvo la noche 15.
- **Discrepancia la noche 15:** 2.300 m da 0,69 (Exp) frente a 0,94 (Fijo); 2.600 m, 0,71 frente a 1,0.

**Grandvalira**
- 2.300 y 2.600 m dan 0,94–1,0, con Tw ≤ −4 de 0,69 a 1,0, en las noches 8 a 14. OBSERVADO.
- La noche 15 baja: 0,79 (Exp) frente a 0,90–1,0 (Fijo), con Tw ≤ −4 de 0,48–0,56.

**Masella: contradicción material, sin promediar**

| Cota | Exp, Tw ≤ −2 | Fijo, Tw ≤ −2 |
|---|---|---|
| 1.700 | 0,00–0,17 (`horas_tw-2_mediana` 0) | 0,88–1,0 |
| 2.000 | 0,00–0,65 | 0,96–1,0 |
| 2.300 | 0,27–1,0 (bajo las noches 14–15) | 1,0 |
| 2.600 | 0,44–1,0 (0,44 la noche 15) | 1,0 |

- Las cifras de la tabla son OBSERVADO.
- **Causa probable (SUPUESTO):** superficie a 1.250 m; el gradiente fijo extrapola un 2 m frío (¿bolsa fría de valle?) y el perfil interpola hacia 850/700 hPa, más templado.
- **Qué motor acierta: UNKNOWN.** No hay observación en la emisión; queda pendiente de contrastar con XEMA.
- Bajo 2.300 m en Masella: «motores en desacuerdo», no ventana.

## 4. Viento como limitante (`viento`)

- **Racha a 10 m** (`racha10m_max_kmh_p50_p90_superficie_modelo`). OBSERVADO.
  - Grandvalira: p50 65–67 y p90 89–97 los días 11–12; p90 96 el día 14.
  - Masella: p90 97 el día 12.
  - Font-Romeu: p90 62–75 los días 11, 12 y 14.
- Racha a la superficie del modelo, no a la cota; máximos del día natural, no de la noche. OBSERVADO.
- Los días 9–12 y 14 coinciden frío y viento fuerte; que limite el rendimiento es SUPUESTO.
- Umbral de cada cañón, capacidad y producción: UNKNOWN.

## 5. Estabilidad nocturna (`estabilidad_noche`)

- `p_estable_ge8h` es ≤0,24 en todas las noches y `horas_mediana` es 0 en todas. La capa 850–700 hPa no aparece estable: el modelo indica mezcla. OBSERVADO.
- No ve inversiones de superficie ni cubetas frías: Pla de Masella UNKNOWN.

## 6. Contraste de precipitación a 10 días (`precip_10d_mm_p10_p50_p90`, en mm y por celda, sin cota)

| Estación | ECMWF | GEFS | ICON (≤5,5 d) |
|---|---|---|---|
| Font-Romeu | 4,6/11,0/19,7 | 3,5/7,4/13,0 | 0,9/3,1/5,5 |
| Grandvalira | 5,6/12,0/23,3 | 4,2/8,8/17,2 | 2,6/5,7/8,7 |
| Masella | 0/1,6/4,0 | 0,4/1,1/4,5 | 0/0/0,6 |

- **GEFS** da entre un 25 % y un 33 % menos que ECMWF en la mediana. Si GEFS acierta, la nieve de la tabla 2 estaría sobrestimada; el desacuerdo es moderado. OBSERVADO.
- **ICON** cubre solo hasta unos 5,5 días, así que no es comparable en total. OBSERVADO.

## 7. Fiabilidad por horizonte

- **Miembros válidos** (`ventanas_noche.*.miembros`): 51 hasta la noche 10. Después, entre 48 y 51 según noche y cota (mínimo 48, la noche 15). Por qué faltan perfiles en esos miembros: UNKNOWN.
- Noche 17 sin publicar (faltan horas).
- **Dispersión del viento a 700 hPa** (p90 − p50, Font-Romeu): 2 km/h el día 8, 21 el día 10, 26 el día 14 y 36 el día 15. OBSERVADO.
- Nieve día 14: p90/p50 ≈ 6–8.

**Confianza:**
- Alta en las fases y en el frío de las noches 8–13.
- Media en la nieve del día 11.
- Baja en la del día 14 y en las noches 15–16.

## Verificación prevista (falsable)

- **Font-Romeu 2.600:** si se observa menos de 2 cm de nieve nueva a ~2.300–2.600 m el 11-12 dic, falla el p10 de Font-Romeu 2.600 (2,4 cm).
- **Grandvalira 2.300:** si se observa menos de 2 cm, falla el p10 de Grandvalira 2.300 (2,2 cm).
- **Masella:** contrastar la Tw de las noches 9–13 a ~1.700–2.000 m con la XEMA para saber qué motor acierta.
