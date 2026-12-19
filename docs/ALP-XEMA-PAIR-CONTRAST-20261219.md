# ALP · XEMA: contraste observado valle–montaña

Replay descriptivo 19/12/2026, ZIP 17306563302, SHA-256
8583b442e771b9cc8861f8b8cdb42564fd785538159d605c8ebe8034868c87af.
CRC, metadatos y SHA-256 de las 24 respuestas verificados; 6624
triples T/HR/P simultáneos V, SH, únicos y dentro de límites físicos.
Sin nuevas consultas meteorológicas.

Altitudes oficiales actuales Meteocat: Vielha–Elipòrt (YN) 1029 m,
Lac Redon (VS) 2245 m. Diferencia 1216 m. Son emplazamientos diferentes,
no una columna vertical observada. Verificar historia de metadatos
antes de inferir cambios físicos. Fuentes:
- https://www.meteo.cat/observacions/xema/dades?codi=YN
- https://www.meteo.cat/observacions/xema/dades?codi=VS
- https://www.meteo.cat/wpweb/divulgacio/equipaments-meteorologics/estacions-meteorologiques-automatiques/xarxa-destacions-meteorologiques-automatiques-xema/informacio-sobre-les-dades-meteorologiques-de-les-ema-que-es-mostren-al-web/

| Ventana 2026 | Pares/esperados | VS más cálida | Gradiente mediano °C/km |
|---|---:|---:|---:|
| 1–8 enero | 336/336 | 13 | -2.92 |
| 1–8 febrero | 336/336 | 0 | -6.41 |
| 1–8 marzo | 336/336 | 0 | -6.46 |
| 1–8 noviembre | 336/336 | 39 | -3.45 |
| 8–15 noviembre | 336/336 | 0 | -6.17 |
| 15–22 noviembre | 336/336 | 0 | -6.00 |
| 22–29 noviembre | 288/336 | 48 | -5.02 |
| 29 noviembre–6 diciembre | 336/336 | 60 | -1.40 |
| 6–11 diciembre | 240/240 | 120 | +0.04 |
| 11–18 diciembre | 48/336 | 0 | -6.25 |

Total 2928/3264 pares esperados; 280 (9.56% de pares válidos) con
temperatura alta mayor; mediana -4.93 °C/km, extremos -13.08 y +5.18.
La frecuencia no es climatología anual; las ventanas no son una
muestra aleatoria, hay autocorrelación y observaciones ausentes.
La comparación no demuestra inversiones de una misma columna ni
valida un predictor. No usar como calibración de gradiente local de
Cerdanya. 6–11 diciembre: 120/240 pares de signo positivo.
La diferencia de presión bruta mediana es 124.9 hPa; compatible
con presión local pero no demuestra referencia instrumental.
Meteocat documenta que la presión mostrada en la web se reduce al
nivel del mar o a 1500 m según altitud; el metadato de variable 34
del archivo no especifica ese tratamiento. Mantener
pressure_reference_verified=false hasta confirmación del proveedor.
No calcular Tw observada con presión no certificada, ni inferir SWE.

El nuevo replay verifica el ZIP exacto desde archivo privado en main,
solo lectura, sin Actions fallback, y usa los mismos timestamps
originales sin desplazarlos. Tests PR offline. No cambios operativos.
Los resultados locales deben reproducirse en CI tras integrar.
Siguiente: contrastar predicciones prospectivas congeladas en ambos
emplazamientos (malla, ciclo, plazo, T, HR, presión con referencia),
estratificar por signo del contraste, y después evaluar AROME estándar
y el baseline de gradiente fijo. Mantener operational_release_ready=false.


## Ampliación: consistencia hidrostática y baseline fijo

Cálculo independiente offline sobre las mismas 2928 parejas. Bajo la
hipótesis no certificada de presión local, estimar e con Magnus sobre
agua y Tv = (T+273.15)/(1-(1-0.622)e/p). Usar el promedio de Tv de los
dos emplazamientos, Rd=287.05 y g=9.80665. Separación hipsométrica
Rd*Tv/g*ln(p_YN/p_VS): mediana 1208.67 m (desnivel geográfico 1216 m),
rango 1184.60–1241.51 m. Estimación p_VS = p_YN*exp(-g*1216/(Rd*Tv)):
residuo mediano -0.70 hPa, MAE 0.858 hPa. 2928/2928 cierres evaluables.
Consistencia física favorable a presión de estación, no verificación
metrológica de referencia: aproximación por extremos, emplazamientos
distintos, gradientes horizontales, sin altura histórica del sensor.
La documentación de reducción Meteocat se refiere a datos mostrados
en web; no certifica el campo bruto 34. Mantener pressure_reference_verified=false.

Baseline fijo: estimar T_VS simultánea a partir de T_YN observada
con -6.5 C/km. Error = estimación menos observación; misma muestra
seleccionada por QC de triples T/HR/P. No hay plazos de pronóstico.

| Estrato retrospectivo | N | Sesgo °C | MAE °C | RMSE °C |
|---|---:|---:|---:|---:|
| Total | 2928 | -2.26 | 3.58 | 4.55 |
| VS más cálida | 280 | -9.50 | 9.50 | 9.59 |
| VS no más cálida | 2648 | -1.50 | 2.96 | 3.63 |

El estrato depende del signo observado y no puede usarse como predictor
sin definir un clasificador prospectivo. Estas métricas son de
transferencia espacial simultánea, no habilidad de un modelo ni
calibración de temperatura o Tw para pistas. No se toca producción,
MAX_GAP, H9/H10 ni se calcula Tw con presión no certificada.
Se añaden contratos y comparación numérica del replay en main.
