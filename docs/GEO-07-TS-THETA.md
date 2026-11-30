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

## 3. Resultados

Pendiente: se añaden en el commit siguiente, sin cambiar el §2.
