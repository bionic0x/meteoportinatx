# Resumen fiel de la auditoría externa «METEOREGIONAL 2.0» (pegada por el usuario, 16-12-2026)
Autor: externo (enlaces con utm_source=chatgpt.com). Declara: evaluó un documento «Instrucciones.txt» (55 secciones, 1.003 líneas) que NO está en el repo; NO inspeccionó el código, despliegues, series ni tests. Puntuaciones orientativas (madurez conceptual 8,5; operativa 4; verificación 3; aprendizaje 2,5; oceanografía/hidrología 3; trazabilidad 4).

## Afirmaciones de carencia (lo que dice que falta)
- 4.1 Jerarquía de modelos estática → matriz dinámica de habilidad; AIFS/AIFS ENS; Open-Meteo es proveedor, no modelo.
- 4.2 No se define independencia de fuentes → registro de dependencias (modelo, condiciones iniciales, contorno, proveedor); no contar apps como consenso.
- 4.3 Añadir calidad observacional, exposición y vulnerabilidad; P(S∩I)=P(I)·P(S|I).
- 4.4 Distinguir frecuencia ensemble / probabilidad calibrada / diagnóstica / oficial; probabilidad por vecindad (5–50 km).
- 5.1 Jerarquía temporal 15 d → 0–30 min, sin pesos fijos hasta calibrar.
- 5.2 Motor de outflows (downburst/DCAPE, cold pool, gust front, regeneración, transferencia de momento, propagación marítima). Episodio Portinatx agosto 2026: diagnóstico previo de bajo impacto; usuario reportó rachas estimadas ~100 km/h y lluvia muy intensa.
- 5.3 Ausencia de datos ≠ ausencia de peligro; 5 estados de calidad (validado, parcial, degradado, caducado, desconocido); fallo de radar nunca baja la vigilancia.
- 5.4 Caducidad: radar ≤10 min, rayos ≤10, estaciones ≤15, satélite ≤20, boyas ≤30, METAR ≤60; hora de observación, no de descarga.
- 6.1 Módulo oceanográfico (SST, oleaje Hs/periodo/dirección, nivel del mar, corrientes, batimetría, setup/runup). 6.2 Hidrología (cuenca, humedad antecedente, tiempo de concentración, torrente, riesgo compuesto lluvia+oleaje). 6.3 Fuentes: SOCIB, PORTUS, Copernicus Marine, EMODnet, AEMET, Meteoclimatic, IGN, IDEIB.
- 7.1 Meteorología por cotas/orientación/sectores (DEM, pendiente, TPI, sky view factor, exposición al viento, sombreado, bosque); niveles de presión bajo el terreno (T925/T850) no deben usarse.
- 7.2 Balance de masa del manto (SWE), densidad, nieve nueva/acumulada/transportada/fusión. 7.3 Innivación técnica (bulbo húmedo Stull, sin inventar rendimiento de cañones). 7.4 Índice de condiciones de esquí que conserva componentes; boletines oficiales de aludes (Météo-France, SMA).
- 8.1 Archivo forense inmutable (predicción congelada antes del evento). 8.2 Métricas MAE, RMSE, bias, Brier, BSS, CRPS, POD, FAR, CSI, FSS, fiabilidad, error temporal y espacial. 8.3 Calibración modelo×localidad×fenómeno×horizonte×régimen con regularización. 8.4 Laboratorio de episodios (DANA Alice 2025, Portinatx ago-2026, DANA 17–20 oct 2026, Pirineo nov 2026, SEPI, episodios sin impacto).
- 9 Cuatro ejes: aviso institucional / peligro local / precaución / calidad observacional; histéresis (escalada, mantenimiento, desescalada, cancelación, degradación, reactivación); estado «desconocido» distinto de bajo.
- 10 Estructura «meteoregional/» con core/ingestion/geography/domains/nowcast/snowpack/... ; núcleo determinista.
- 11 15 agentes (SYNOPTIC… CONTRARIAN obligatorio en severos); empezar como módulos.
- 12 Constitución de 15 principios.

## Roadmap de 16 paquetes
P0: 01 contrato común de datos y trazabilidad; 02 control de calidad y caducidad de fuentes; 03 archivo inmutable de predicciones; 04 motor de alertas y modo degradado.
P1: 05 nowcasting por objetos y outflows; 06 ensembles y probabilidades espaciales; 07 verificación y calibración; 08 DEM, exposición y microclimas; 09 oceanografía y batimetría.
P2: 10 hidrología e inundación compuesta; 11 manto nivoso; 12 simulador de innivación; 13 reconstrucción forense; 14 integración climatológica SEPI; 15 agentes y revisión adversarial.
P3: 16 UI/UX unificada y documentación bilingüe.

## 16 tests de regresión propuestos
T01 radar no disponible → degradado, nunca falso despejado · T02 dos proveedores del mismo modelo → no independientes · T03 CAPE extremo sin disparo → no escalar · T04 tormenta marítima sin impacto directo → evaluar outflow · T05 racha máxima acumulada ≠ instantánea · T06 CET/CEST sin desplazar ventanas · T07 nivel de presión bajo terreno excluido · T08 inversión de valle → no gradiente estándar · T09 nieve marginal: copo/cuajado/acumulación · T10 cañón sin ficha → no inventar rendimiento · T11 observación extrema no corroborada → preservar y etiquetar · T12 ensemble con 0 miembros → no certeza de ausencia · T13 aviso oficial activo siempre visible · T14 predicción histórica no modificable · T15 cambio de pesos exige validación independiente · T16 paridad ES/EN.
