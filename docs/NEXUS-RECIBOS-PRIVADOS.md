# NEXUS · recibos privados de consumo

Primera fase de ledger: un recibo por ejecución y tentativa de ALP RC3,
en `nexus/requests/v1/alp-operate/<run_id>-<attempt>.json` del archivo
privado existente. Se utiliza el backend DATA-PERSIST, sin añadir
credenciales ni infraestructura. Se rechazan conflictos y se lee de
nuevo el objeto completo después de guardar. La identidad es
determinista; repetir exactamente el mismo recibo es idempotente.
Una tentativa distinta no se fusiona con otra.

## Activación

Solo el workflow privado de ALP, condicionado además por
`NEXUS_REQUEST_ARCHIVE=activo`. La variable queda sin activar hasta
revisión del titular y CI. No se toca el archivo de observaciones ni
los recibos RC3. No se publican rutas, nombres de proceso, URLs,
parámetros, contenido, ubicaciones ni datos de Drive. Solo identificador
de ejecución/commit y agregados por hora de cinco hosts públicos NWP.
No se requieren credenciales nuevas. Sin registros, UNKNOWN; con filas
válidas y rechazadas, PARTIAL. El hash es integridad, no autenticidad.

## Límites

- Registro de intentos urllib observados, no unidades de cuota.
- Una ejecución abortada puede no producir recibo; ausencia no es cero.
- Las pruebas usan disco local; falta verificación real en Drive.
- Drive no ofrece exclusión mutua mediante este contrato: no usar
  existencia de fichero como reserva atómica de cuota.
- No se agregan aún varios agentes o ejecuciones ni se coordinan
  ventanas de adquisición. No se concede permiso de redistribución.
- El paso adicional se ejecuta tras la operación incluso si esta falla,
  salvo cancelación/timeout. Su propio fallo es visible en CI.
- Mantener la puerta de cuota de almacenamiento de 1 GB libre.
