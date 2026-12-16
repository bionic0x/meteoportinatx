# Archivo de pares radar–pluviómetro (#21)

**Estado: formato y herramienta listos; todavía sin pares reales ni automatización.**

- **Problema:** `bias_pairs` vivía solo en el `state.json` local del motor, que Pages/CI no conserva; por eso la comparativa radar–pluviómetro daba `n=0` en cada ciclo publicado.
- **Destino (decisión del titular):** el archivo del propio repositorio, `archivo/radar-pluviometro/pares.jsonl` (ruta ya designada para versionar `.jsonl`).
- **Qué cambia:** `update_bias` publica en `governance.bias_radar_gauge.pares_nuevos` solo los pares de ese ciclo. `scripts/radar_gauge_pairs.py <core.json>` los añade al archivo: idempotente por (estación, lectura), descarta pares malformados sin rellenarlos y no escribe nada si el ciclo no trae pares (ausencia = UNKNOWN, no 0). `--check` solo cuenta.
- **Qué NO hace:** no cambia la relación Z–R ni umbrales (la bandera sigue siendo «revisión humana»), no toca avisos oficiales y no calibra nada: son pares indicativos (±2,5 km), no una calibración.
- **Workflow (propuesta, INERTE):** `.github/workflows/pares-radar-pluviometro.yml` descarga el `core.json` ya publicado en Pages y añade los pares nuevos en la rama `datos/radar-pluviometro` (commits normales, sin force-push; nunca `main`). No hace nada hasta que el titular defina la variable de repositorio `PARES_RADAR_ACTIVO=true`. Solo ese job tiene `contents: write`, y no usa ningún secreto salvo el `GITHUB_TOKEN` efímero. Si el ciclo no trae pares, no escribe nada.
- **Antes de activarlo:** revisar el workflow y la rama; decidir si la rama de datos se fusiona alguna vez en `main` o se consulta directamente. No se ha ejecutado nunca en GitHub: solo se probó localmente el script y la sintaxis YAML.
- **Antes (ya no pendiente):** quién ejecuta el script y hace el commit. Hacerlo desde un workflow exige `contents: write` sobre una rama; no se ha añadido ningún workflow. Hasta entonces el archivo solo se alimenta a mano o desde una máquina con el motor.
- **#21 sigue sin cumplirse:** faltan pares reales acumulados y la validación física antes de tocar umbrales.
