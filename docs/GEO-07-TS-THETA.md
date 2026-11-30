# GEO-07 · Error del proxy de temperatura estática seca (T_s) frente a la temperatura potencial (θ)

**Autorizado por el titular el 30-11-2026:** se estudia el error sin evaluar habilidad ni seleccionar episodios.
**Estado:** el método (§2) se fija y se registra en un commit **antes** de calcular nada. Los resultados (§3)
llegan en un commit posterior del mismo PR. El protocolo GEO-07 no se congela ni se modifica aquí.

## 1. Pregunta

El proxy de föhn 07e-P usa T_s = T + g·z/c_p porque las estaciones transfronterizas no tienen presión observada
(protocolo v0.3, §4). ¿Cuánto se separa la diferencia de T_s entre dos estaciones de la diferencia de θ, que es
la referencia física, cuando las dos tienen presión observada?

En una columna hidrostática con gradiente adiabático seco, las dos diferencias valen cero. Se separan por:
- los gradientes horizontales de presión;
- la desviación del perfil real respecto del hidrostático y adiabático;
- el factor de escala (1000/p)^κ, que hace que Δθ no sea exactamente ΔT_s.

## 2. Método (fijado antes de calcular)

- **Estaciones** (XEMA, con presión observada; altitudes de los metadatos de `scripts/geo07_coverage.py`):
  Puigcerdà (YA, 1.214 m), Das-Aeròdrom (DP, 1.096 m), La Seu d'Urgell-Bellestar (CD, 849 m) y Núria
  (DG, 1.971 m).
- **Pares:** las 6 combinaciones. No son los pares transfronterizos de 07e, que no tienen presión: son un banco
  de pruebas del proxy en la misma región.
- **Periodo y muestra:** del 01-01-2015 al 31-12-2025, **todas** las horas en punto con T y P válidas en las dos
  estaciones. Rangos de validez: −50 ≤ T ≤ 50 °C y 500 ≤ P ≤ 1.100 hPa. No se selecciona ningún día, episodio,
  régimen ni hora del día. Una hora que falta en una estación no se rellena.
- **Fórmulas:**
  - θ = (T + 273,15)·(1000/P)^(R_d/c_p) y T_s = T + 273,15 + g·z/c_p;
  - g = 9,80665 m/s², c_p = 1.004,64 J/(kg·K) y R_d = 287,04 J/(kg·K);
  - **error** e = Δθ − ΔT_s en K, con Δ = estación a − estación b.
- **Salidas descriptivas** por par, por mes y por hora UTC:
  - n, media, desviación típica y percentiles 5, 50 y 95;
  - fracción de horas con |e| > 0,5 K y > 1 K;
  - dispersión tras quitar el sesgo constante del par (mediana);
  - **concordancia de umbral:** horas con |Δθ| ≥ 2 K, con |ΔT_s| ≥ 2 K y con ambas, en el mismo sentido. El
    umbral de 2 K es el de R1. Mide el proxy frente a su referencia, **no la habilidad de ningún modelo ni
    regla**.
- **Lo que no se hace:**
  - no se mira el föhn, ni HR, ni viento;
  - no se ajusta ningún umbral;
  - no se cambian el núcleo (`geo07_core.py`) ni el motor.
- **Reproducción:** `python scripts/geo07_ts_theta.py --cache <dir fuera del repositorio> --out
  docs/datos/geo07-ts-theta`. El SHA-256 de los datos de origen queda en `metadatos.json`.

## 3. Resultados (calculados el 30-11-2026; el §2 no ha cambiado)

Datos en [`datos/geo07-ts-theta/`](datos/geo07-ts-theta/): `resumen.csv`, `mensual.csv`, `horario.csv` y
`metadatos.json`, con el SHA-256 de origen. Horas válidas por estación: YA 85.450, DP 96.244, CD 96.273 y
DG 96.073. Puigcerdà tiene menos horas con presión que las demás.

| Par | Δz (m) | n horas | Media e (K) | p05 / p95 (K) | DE (K) | Fracción \|e\| > 0,5 K | p95 de \|e − sesgo\| (K) |
|---|---|---|---|---|---|---|---|
| YA–DP | 118 | 85.413 | +0,06 | −0,06 / +0,20 | 0,08 | < 0,1 % | 0,16 |
| YA–CD | 365 | 85.442 | +0,01 | −0,14 / +0,15 | 0,09 | < 0,1 % | 0,18 |
| DP–CD | 247 | 96.236 | −0,05 | −0,21 / +0,11 | 0,10 | < 0,1 % | 0,19 |
| YA–DG | 757 | 85.267 | −0,13 | −0,44 / +0,13 | 0,17 | 3,0 % | 0,35 |
| CD–DG | 1.122 | 96.065 | −0,14 | −0,47 / +0,14 | 0,19 | 3,9 % | 0,37 |
| DP–DG | 875 | 96.036 | −0,19 | −0,59 / +0,13 | 0,22 | 9,0 % | 0,43 |

En ningún par supera |e| > 1 K más del 0,05 % de las horas. Los porcentajes salen de valores redondeados a
milésimas.

**Concordancia con el umbral de 2 K** (horas con |Δθ| ≥ 2 K y cuántas de ellas también tienen |ΔT_s| ≥ 2 K
en el mismo sentido). No es habilidad; es el proxy frente a su referencia:

| Par | \|Δθ\| ≥ 2 K | Ambos | Δθ sí, ΔT_s no | ΔT_s sí, Δθ no |
|---|---|---|---|---|
| YA–DP | 36.142 | 35.034 (96,9 %) | 1.108 | 1 |
| YA–CD | 36.029 | 34.652 (96,2 %) | 1.377 | 39 |
| DP–CD | 33.069 | 30.302 (91,6 %) | 2.767 | 81 |
| YA–DG | 59.488 | 58.151 (97,8 %) | 1.337 | 14 |
| CD–DG | 71.881 | 71.129 (99,0 %) | 752 | 148 |
| DP–DG | 73.793 | 72.889 (98,8 %) | 904 | 63 |

**Lectura (OBSERVADO en estos pares):**
1. En el sur de la Cerdanya y el Urgell, el error típico del proxy es de **décimas de grado**: el 95 % de las horas
   queda por debajo de unos 0,6 K en valor absoluto, incluido el peor par. Es un orden de magnitud menor que el
   umbral de 2 K de R1.
2. El error **crece con el desnivel** y tiene un **sesgo negativo** en los pares con Núria: ΔT_s algo mayor que
   Δθ. Es más negativo en invierno y de madrugada (medias mensuales de hasta −0,36 K y horarias de hasta
   −0,35 K a las 05 UTC en DP–DG), cuando el perfil se aleja más del adiabático.
3. Cerca del umbral, el proxy **pierde** casos más que inventarlos: entre el 1 % y el 8 % de las horas con
   |Δθ| ≥ 2 K no llegan a 2 K con T_s, y casi nunca ocurre lo contrario. Quien use 07e-P debe tratar como
   **dudosa** una banda de unos ±0,5 K alrededor del umbral, en lugar de una decisión binaria. Es una propuesta
   para el PR de congelación, no un cambio aplicado.

## 4. Límites (importantes para 07e)

- **No mide el caso que más importa.** Los cuatro pares están en la vertiente sur y en la misma red. En un
  episodio de föhn, el dipolo de presión a través de la divisoria puede ser de varios hPa. El error de θ es de
  ~0,5 K por cada 5 hPa de anomalía horizontal (prueba sintética en `tests/test_geo07_ts_theta.py`), así que en
  pares transfronterizos como Aston–Das el error puede ser **mayor** que aquí y **concentrarse justo en los días
  de föhn**. Sigue en UNKNOWN mientras no haya un par transfronterizo con presión en los dos lados.
- Son estadísticos de todas las horas: describen el proxy, no su comportamiento condicionado al régimen. El
  desglose por régimen exige la clasificación ERA5 (CDS) y se hará sin seleccionar episodios.
- Altitudes de los metadatos de la XEMA. Un error de ±10 m en z desplaza T_s unos ±0,1 K de forma constante;
  queda dentro del sesgo del par.
- Hora UTC, según la publicación de la XEMA en datos abiertos (SUPUESTO).
- Sin verificación independiente; está prevista a partir del 2-12.
