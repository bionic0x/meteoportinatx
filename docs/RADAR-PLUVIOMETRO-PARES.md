# Archivo de pares radar–pluviómetro (#21)

**Estado: formato y herramienta listos; todavía sin pares reales ni automatización.**

- **Problema:** `bias_pairs` vivía solo en el `state.json` local del motor, que Pages/CI no conserva; por eso la comparativa radar–pluviómetro daba `n=0` en cada ciclo publicado.
- **Destino (decisión del titular):** el archivo del propio repositorio, `archivo/radar-pluviometro/pares.jsonl` (ruta ya designada para versionar `.jsonl`).
- **Qué cambia:** `update_bias` publica en `governance.bias_radar_gauge.pares_nuevos` solo los pares de ese ciclo. `scripts/radar_gauge_pairs.py <core.json>` los añade al archivo: idempotente por (estación, lectura), descarta pares malformados sin rellenarlos y no escribe nada si el ciclo no trae pares (ausencia = UNKNOWN, no 0). `--check` solo cuenta.
- **Qué NO hace:** no cambia la relación Z–R ni umbrales (la bandera sigue siendo «revisión humana»), no toca avisos oficiales y no calibra nada: son pares indicativos (±2,5 km), no una calibración.
- **Pendiente (decisión del titular):** quién ejecuta el script y hace el commit. Hacerlo desde un workflow exige `contents: write` sobre una rama; no se ha añadido ningún workflow. Hasta entonces el archivo solo se alimenta a mano o desde una máquina con el motor.
- **#21 sigue sin cumplirse:** faltan pares reales acumulados y la validación física antes de tocar umbrales.
