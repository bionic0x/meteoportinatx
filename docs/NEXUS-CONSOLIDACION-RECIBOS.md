# NEXUS · consolidación de recibos ALP y NWP

Tras #310, se amplía al workflow NWP-05 real que ya usa el mismo
archivo privado. No se añaden secretos a nuevos workflows, ni se
cambian los permisos. Solo main, modo real y las tres variables
NWP_CAPTURE, GDRIVE_ARCHIVE, NEXUS_REQUEST_ARCHIVE en activo.
No se activa ninguna variable ni se ejecuta una captura adicional.
La auditoría general de hosts #256 sigue intacta: la proyección
NWP filtra a los cinco hosts aprobados después de comprobar
coherencia de los agregados. No persiste los demás hosts.

Consolidación de solo lectura (identidades de ejemplo, no reales):

```bash
python3 scripts/nexus_request_receipts.py --backend gdrive \
  --receipt alp-operate:100:1 --receipt nwp-capture:101:1
```

Comprueba tamaño y SHA-256 frente a los metadatos de almacenamiento,
identidad, esquema, estado, horas y hosts. Valida antes de agregar.
Las identidades repetidas se contabilizan una sola vez; una nueva
tentativa se cuenta por separado. Sin recibos válidos con datos,
el total es null y UNKNOWN, nunca cero por ausencia. Los resultados
son siempre una cobertura parcial del presupuesto global, incluso
si todos los recibos seleccionados son válidos. El hash no autentica
quién generó un recibo ni evita alteración simultánea de contenido
y metadatos. Límite 200 identidades por consulta. No hay listado
automático, reserva atómica, medición de coste facturable, inferencia
de consumo no instrumentado, publicación o modificación de datos.
Falta comprobar dos escrituras reales, una por agente, antes de
utilizar el informe para decisiones de cuota.
