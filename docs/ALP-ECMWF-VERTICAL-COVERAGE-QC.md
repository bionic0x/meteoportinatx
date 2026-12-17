# ALP RC3 — trazabilidad de cobertura vertical por modelo

## Incidencia reproducida: 17 de diciembre de 2026

Ejecución privada [#50160296886](https://github.com/bionic0x/meteoportinatx/actions/runs/50160296886), commit `dd2273833`. Recuperación, generación y restauración en Drive **PASS**; **no** significa que todos los modelos verticales produjeran Tw útil.

- `ecmwf_ifs025` (06 Z): Masella **0/20.900** horas-pista; La Molina **0/13.200**.
- `ncep_gfs_seamless` (12 Z): Masella **20.900/20.900**; La Molina **13.200/13.200**.
- Ensemble ECMWF: 9 bloques de 24 h admitidos por punto base/superior; **no** equivalen a perfiles verticales sobre pistas.
- Pares maduros y emparejados de observación-pronóstico en ese ciclo: **0**.

La causa exacta de las cero horas-pista ECMWF **no está demostrada**. Posibles mecanismos separados: respuesta sin series de geopotencial, T o HR por nivel; unidades no reconocidas; muestras no finitas; capas por debajo de la superficie modelo; perfiles no monótonos; bandas fuera de envolvente vertical; separación mayor que `MAX_GAP=1500 m`. No aplicar un gradiente fijo ni ajustar `MAX_GAP` sin validación de la física.

## Cambios de auditoría

- `alp_microclimate.py`: añade, sin alterar los cálculos, `quality.status` por modelo y estación (`VALID`, `PARTIAL_VERTICAL_COVERAGE`, `NO_VERTICAL_COVERAGE`, `UNKNOWN_NO_TERRAIN_COVERAGE`), numerador y denominador de horas-pista. `input_evidence` consigna campos ausentes, longitudes no coincidentes, unidades incompatibles, valores no finitos y número de columnas con 0, 1 o ≥2 niveles físicamente admisibles.
- `alp_forecast.py`: conserva los modelos y la serie original, pero transporta `vertical_quality` explícita por estación.
- `alp_refresh.py`: añade a su recibo privado los estados de cobertura por modelo y los `profile_models_with_first_block_coverage`. Preserva `profile_models` como lista de modelos presentes **sin** reinterpretarla como modelos utilizables.
- El gate `fresh()` existente continúa exigiendo cobertura completa de primeras 24 h en al menos un perfil por dominio y ensemble de 10 miembros en puntos base/superior. **No se relajan** edad, linaje, presión, geometría, RH, presión por nivel, esquemas ni ausencia→cero.

La auditoría se incluye en el archivo privado ALP. No es un boletín oficial, no demuestra skill y no autoriza a operar innivación.

## Validación para cerrar #261

1. Ejecutar `alp-operate.yml` con archivo real bajo esta versión; recuperar el recibo privado `vertical_quality`.
2. Identificar con evidencias el primer fallo ECMWF: nombre/campo/unidad/valor o geometría (sin publicar datos privados ni tokens).
3. Confrontar GFS y ECMWF sobre **las mismas** altitudes y horas; dejar trazabilidad de diferencias por proveedor.
4. Si el proveedor corrige la respuesta, comparar resultados de una segunda captura congelada; nunca modificar la original.
5. Conservar `matched_forecast_pairs=0` hasta disponer de pares maduros QC y un verdadero scoring fuera de muestra.

**Estado:** instrumentación y tests sintéticos; NO se declara recuperada la vertical ECMWF hasta prueba prospectiva real.
