# GEO-05 · Grandvalira / ALP H10 — evidence extension (2026-12-18)

## ES

El informe externo «Review exhaustiva de Grandvalira (temporada 2026-2027)» se considera fuente candidata; el registro JSON conserva únicamente cifras y cronología contrastadas con publicaciones del operador. No reproduce el informe ni sustituye los datos históricos de GEO-05. Las declaraciones nominales no son telemetría ni validación independiente.

- Grandvalira: 515.000 m³ de almacenamiento nominal (antes 370.000), 6.250 m³/h de agua y 795 cañones simultáneos nominales; no inventario instalado.
- Ordino Arcalís: 44.000 m³ (antes 8.000), 950 m³/h. Pal Arinsal: 1.640 m³/h, almacenamiento UNKNOWN.
- Las tres nuevas balsas son partes de los totales, nunca reservas adicionales. No se asigna capacidad a redes SAETDE/ENSISA sin documentación de circuitos.
- El 66% es cobertura de superficie agregada del grupo, no kilómetros lineales de Grandvalira. El 22% también es agregado.
- El cociente nominal almacenamiento/caudal da 82,4 h y 46,3 h respectivamente bajo el supuesto de depósitos llenos y totalmente utilizables, sin recarga. No es autonomía real ni entrada automática al replay H10.
- Los anuncios del 1 y 3 de diciembre y el balance con sello visible del 9 de diciembre (08:16); el cuerpo dice que el 9 es mañana, por lo que se usa el límite conservador del 9 son evidencia distinta; no se adelanta la disponibilidad del balance a las fechas de apertura. Los 34 y 41 km anunciados no se convierten en hechos observados.
- Los remontes proyectados para 2027-28 se excluyen del grafo actual.

### Puertas siguientes

1. Geolocalizar balsas y salas mediante fuentes autorizadas; documentar circuitos y capacidad útil, almacenamiento inicial, aportaciones y potencia.
2. Obtener datos meteorológicos fechados y observaciones QC para 15 nov–18 dic. Separar previsión archivada de reconstrucción retrospectiva; no ajustar y evaluar sobre la misma muestra.
3. Reutilizar H10.3/H10.4 y replay H10-RC1; solo escenarios explícitos mientras falte capacidad útil y telemetría. No equiparar apertura con volumen producido.
4. Validar por sector con registros de producción, espesor/SWE y partes fechados; conservar exclusiones, denominadores y baseline independiente.
5. Conectar al dashboard únicamente tras revisar datos y CI. Sin cambios de pesos, producción, Render, Pages ni archivos privados en esta fase.

## EN

The external review is a candidate source. The JSON registers independently cross-checked operator announcements, not independently measured production. Nominal storage and flow are upper-level declarations, not usable storage, current fill, refill, electrical limits or sector circuit data. New reservoir volumes are included in totals; unknown values remain null. Group area coverage is not piste length. The 795 count means simultaneous operation, not installed fleet.

Opening announcements, conditional targets and retrospective operator reports have separate event and publication dates. No future information is allowed in a historical forecast. Opening is an indirect operational outcome, not measured snowmaking volume. Reuse existing GEO-05 and H10 modules; no automatic ingestion, operational changes or skill claim. Next gates: licensed geospatial inventory, circuit constraints, archived NWP and QC observations, sector validation, independent review and dashboard integration.

Data: [andorra-20261218.json](datos/innivacion/andorra-20261218.json). Sources are attached to each evidence record or the hydraulic declaration.

## Inventario espacial / Spatial inventory (phase 2)

[andorra-assets-20261218.json](datos/innivacion/andorra-assets-20261218.json) lists seven declared hydraulic assets and seven sector operators. Two pump/reservoir associations are documented; no physical pipe edges are established. Coordinates, individual pump flows, boundaries and circuit assignments remain UNKNOWN. Operator boundaries must not be used as circuit boundaries. Peretol attribution is a historical access-operation report, not a current concession or hydraulic map. SEMSA's project entry is indexed; exact location remains unverified. IDE Andorra OGC and LiDAR are candidate sources; the legal notice restricts commercial reuse. Check product-specific rights, dates and coordinate precision before acquiring or publishing geometry. No map tiles or private data copied. No operational routing or autonomous control.
