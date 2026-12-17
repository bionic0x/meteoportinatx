# Archivo de pares radar–pluviómetro (#21)

**Estado: herramienta y workflow propuesto (inerte, nunca ejecutado en GitHub); todavía sin pares reales.**

- **Problema:** `bias_pairs` vivía solo en el `state.json` local del motor, que Pages/CI no conserva; por eso la comparativa radar–pluviómetro daba `n=0` en cada ciclo publicado.
- **Destino (decisión del titular):** el archivo del propio repositorio, `archivo/radar-pluviometro/pares.jsonl` (ruta ya designada para versionar `.jsonl`).
- **Qué cambia:** `update_bias` publica en `governance.bias_radar_gauge.pares_nuevos` solo los pares de ese ciclo. `scripts/radar_gauge_pairs.py <core.json>` los añade al archivo: idempotente por (estación, lectura), descarta pares malformados sin rellenarlos y no escribe nada si el ciclo no trae pares (ausencia = UNKNOWN, no 0). `--check` solo cuenta.
- **Qué NO hace:** no cambia la relación Z–R ni umbrales (la bandera sigue siendo «revisión humana»), no toca avisos oficiales y no calibra nada: son pares indicativos (±2,5 km), no una calibración.
- **Workflow (propuesta, INERTE):** `.github/workflows/pares-radar-pluviometro.yml` descarga el `core.json` ya publicado en Pages y añade los pares nuevos en la rama `datos/radar-pluviometro` (commits normales, sin force-push; no escribe en `main` por diseño, **no porque el token lo impida**: para imponerlo hace falta una protección de rama o ruleset sobre `main`, decisión del titular). No hace nada hasta que el titular defina la variable de repositorio `PARES_RADAR_ACTIVO=true`. Solo ese job tiene `contents: write`, y no usa ningún secreto salvo el `GITHUB_TOKEN` efímero. Si el ciclo no trae pares, no escribe nada.
- **Antes de activarlo:** revisar el workflow y la rama; decidir si la rama de datos se fusiona alguna vez en `main` o se consulta directamente. No se ha ejecutado nunca en GitHub: solo se probó localmente el script y la sintaxis YAML.
- **Endurecido tras revisión independiente:** el `core.json` se trata como dato no confiable (lista blanca de claves, tope de 500 pares por ciclo, tamaño máximo de descarga y de archivo, `pipefail`, rama de datos que nace vacía, un reintento tras push rechazado). **UNKNOWN:** si `pares_nuevos` conserva los pares de ciclos intermedios que no llegan a un `core.json` publicado (cadencia de 6 h): el archivo puede no ser completo.
- **#21 sigue sin cumplirse:** faltan pares reales acumulados y la validación física antes de tocar umbrales.

**Validación del archivo:** lista blanca explícita de relaciones Z–R (`marshall_palmer`, `tropical`), valores no negativos y finitos, emisión con zona horaria, origen de muestreo conocido. `--check` deduplica igual que la escritura y el límite de tamaño se aplica antes de añadir. No certifica QC instrumental ni sustituye la comparación real.
