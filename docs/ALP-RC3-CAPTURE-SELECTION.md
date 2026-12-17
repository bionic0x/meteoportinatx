# ALP RC3 — recuperación aislada y selección de capturas

Incidencia del 17/12/2026, [workflow #50119328005](https://github.com/bionic0x/meteoportinatx/actions/runs/50119328005): la última captura archivada se recuperó con `rechazadas=[]` y `conflictos=[]`, pero el derivador de perfiles informó `models: 0` y la ejecución se detuvo. Un archivo íntegro no implica cobertura utilizable.

## Regla de selección

- Se listan capturas completas del archivo NWP original y se prueban como máximo cinco, de la más reciente a la más antigua.
- Cada candidata se recupera mediante su marca UTC **exacta**, con índice y bytes originales en un directorio diferente; no se fusionan perfiles de fechas diferentes.
- Se verifica la descarga, su integridad, el derivador vertical, el pronóstico construido, linaje con terreno/topología y `fresh()` (modelo, primeras 24 h, ensemble y tiempos). Los fallos de cada candidata se registran con categoría y tipo, nunca con credenciales.
- Si ninguna es válida, el refresco falla sin emitir recibo de éxito ni publicar nuevos objetos en Drive. No se suplen datos faltantes con cero, no se ajustan umbrales y no se reutiliza una captura caducada.
- La selección y rechazos se incluyen solo en el **recibo privado**; no se añaden a la web pública. `operational_release_ready` sigue siendo `false`.
- El parámetro opcional `--marca` en `nwp_archivo_release.py recuperar` permite recuperar una captura exacta; los usos anteriores de la CLI siguen sin cambios.

## Validación pendiente

Los tests sintéticos prueban aislamiento, rechazo y continuidad. La CI no sustituye al replay end-to-end con capturas reales: exigir ejecución correcta del job `alp-operate.yml`, lectura de su recibo en Drive y evidencia de cobertura por Masella y La Molina. Si no existen capturas aptas y recientes, el fallo sigue siendo el resultado científicamente correcto.
