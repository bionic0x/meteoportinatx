# Nieve y esquí: previsión propia D+1 a D+10

La tarjeta propia reutiliza `extended.json` generado por el colector. No
consulta fuentes adicionales ni escribe un parte de agente. Muestra días UTC
completos, las seis estaciones ya soportadas por pirineo_meta, base/cota alta,
un modelo determinista explícito y fracciones de miembros por umbral con
denominadores de familias independientes. Un cero válido se conserva; un
hueco no se interpola. Capturas con edad superior a seis horas o futura
quedan UNKNOWN. La cadencia local por defecto es tres horas.

No se deduce apertura, espesor observado, aludes, ni producción. La tabla
del agente permanece separada y requiere esqui.json. AEMET requiere
AEMET_API_KEY y respuesta válida. La integración de partes oficiales
automatizados y de perfiles ALP por pista sigue pendiente.
