# NEXUS · auditoría privada de ejecución Mac y Render

Esta extensión reutiliza el contador del #306. No añade un endpoint,
no sube registros a GitHub Pages ni a Drive y no modifica las cuotas.
El modo local solo se instrumenta si el usuario arranca con la configuración
explícita. En procesos largos de Nowcast se vacían contadores al final
de cada ciclo; el exportador de Render los escribe al salir de cada hijo.
Un vaciado correcto reinicia los contadores para no duplicar al cerrar.

## Mac (repositorio local)

```bash
cd ~/Developer/meteoportinatx
mkdir -p "$HOME/.local/state/meteoportinatx"
export METEO_REQUEST_LOG="$HOME/.local/state/meteoportinatx/request-audit.jsonl"
export METEO_REQUEST_HOSTS=api.open-meteo.com,ensemble-api.open-meteo.com,historical-forecast-api.open-meteo.com,previous-runs-api.open-meteo.com,single-runs-api.open-meteo.com
PYTHONPATH="$PWD/scripts/audit" python3 src/nowcast.py serve --port 8787 --pirineo-source shared --open
```

En otra terminal, lectura local sin red:
```bash
cd ~/Developer/meteoportinatx
python3 scripts/request_audit.py local --log "$HOME/.local/state/meteoportinatx/request-audit.jsonl"
```

## Render

El blueprint render.yaml declara las tres variables de entorno para
instrumentar el backend y sus hijos. El archivo queda en /tmp del servicio
gratuito, no durable. La configuración de un servicio existente puede no
sincronizarse automáticamente con el blueprint; comprobarla antes de
redeplegar. No se habilita un disco de pago ni un canal de publicación.

## Límites

- Solo intentos urllib de hosts NWP autorizados, no unidades de cuota.
- No contabiliza todos los clientes, los procesos muertos antes del vaciado
  ni las solicitudes que se pierdan por errores de escritura.
- Registros append-only con permisos 0600 para archivos nuevos. No son un
  ledger transaccional ni resistente a manipulación; un fallo de escritura
  parcial puede dejar una línea inválida. El resumen no certifica integridad.
- Sin retención o rotación automática, sincronización entre máquinas ni
  cálculo de presupuestos; mantener los ficheros fuera del repositorio.
- Sin archivo, el comando local declara UNKNOWN, no cero peticiones.
