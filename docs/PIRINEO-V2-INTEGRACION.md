# Pirineo V2 · integración del 16 de diciembre de 2026

## Inventario y recuperación

La copia inicial `f0c86a5` se actualizó por avance rápido hasta `675d2fc`, 187 commits.
En GitHub Actions, [49867785348](https://github.com/bionic0x/meteoportinatx/actions/runs/49867785348)
publicó `359b232`. La ejecución [49868731030](https://github.com/bionic0x/meteoportinatx/actions/runs/49868731030)
de `675d2fc` superó las pruebas y la exportación. Pages no encontró el artefacto durante el despliegue,
aunque posteriormente figuraba en la API. Se añade una espera de 20 segundos entre subida y consumo.
Verificar cada publicación por SHA en Actions y comprobar la ruta pública cuando la red lo permita.

| Ruta | Entrega |
|---|---|
| `/pirineo/` | Consola integrada. El explorador vive en Vigilancia |
| `/pirineo/v2/` | Redirección que conserva la pestaña |
| `/pirineo/clasica/` | Consola anterior independiente |
| `lab/v07/` | Prototipo de investigación. Pages comparte el dibujante ASI y excluye sus instantáneas |

La reversión del cambio completo se hace mediante un commit de reversión y el mismo flujo de pruebas y publicación.
La consola clásica sigue accesible durante la transición.

## Tarea y aceptación

Seleccionar una localidad en el mapa o con el teclado, compararla con una estación y recorrer las horas.
En escritorio y móvil deben cumplirse estos criterios.

- El marcador y la ficha identifican el mismo punto. La tabla distingue modelos y conserva ceros publicados.
- La hora cambia las series, el corte y los campos disponibles. El corte sigue la trayectoria fija Andorra–Cerdanya.
  Los perfiles norte y sur y las capas de AROME conservan su propia procedencia.
- Avisos oficiales, observación de hasta 90 minutos y diagnóstico se mantienen separados.
- La nieve nueva se suma en tres horas completas. Espesor y pistas proceden del parte. El simulador térmico
  estima temperatura y potencial puntual bajo supuestos visibles. Ninguna de sus salidas indica apertura.
- Si falta un parte o la consulta de la fuente o su generación supera 30 h, la comparación queda sin cifras
  operativas. La pestaña de esquí permite inspeccionar el parte antiguo marcado. El flujo no genera partes de terceros.
- Sin campos compatibles sigue disponible el mapa del motor. La fecha del ciclo sigue visible.
- Controles accesibles por teclado, etiquetas de gráficos, animación manual respetando movimiento reducido,
  tablas desplazables y ausencia de desbordamiento de página a 360 px.

## Contrato de datos

`scripts/pirineo_v2.py site/pirineo/api` genera `espacio.json` opcional para la exportación.
La clave `issued` debe coincidir con la exportación de `core.json`. Es la hora de exportación,
no la inicialización de cada proveedor. El esquema `pirineo-v2/1` contiene los siguientes campos.

- `extra[modelo][id]` emplea el contrato de `compact_series`, coordenadas y altitud de cada POI.
  GFS global y GEM global se consultan por separado y quedan fuera de avisos y ponderaciones.
- `fields` usa ASI 0.3 de ICON-EU para 48 h. Se muestrea cada tres horas. Superficie a 0,08°,
  sinóptica a 0,5° y 13 perfiles. Las horas UTC de los tres bloques deben coincidir.
  Se rechazan ciclos adicionales de más de ocho horas o del futuro. No se usa un archivo antiguo como respaldo.
- El generador filtra θe con pesos binomiales antes del gradiente, enmascara el terreno y exige
  otra celda adyacente para dibujar un frente. El criterio experimental todavía requiere verificación meteorológica.
- El DEM alcanza 42,80° N. Las cuatro nuevas series reutilizan las muestras orográficas de las mismas coordenadas.
  Ascou, Mijanès y Camurac son aproximadas. Se mantienen el corte y el ámbito de los avisos. La cobertura de rutas depende de la malla disponible. Aude queda sin cobertura departamental. La ausencia de avisos no acredita seguridad.

## Verificación pendiente en explotación

Medir cobertura real de GFS y GEM y consumo de cuota de Open-Meteo. Validar el primer DEM y los desvíos de cota.
Contrastar los frentes con análisis independientes. Revisar rendimiento en móvil físico y accesibilidad completa.
Faltan una fuente autorizada de partes actualizados y calibración local de la simulación.

## Continuidad de las capas

La exportación opcional toma la primera hora UTC de las series del motor y fija inicio y fin de cada consulta.
Una respuesta con horas distintas se excluye. Se escribe el resultado de cada bloque válido mediante reemplazo
atómico. Superficie y 3D dependen de la misma malla. El corte térmico y la sinóptica pueden mostrarse por separado.
Los controles de hora del mapa y de Atmósfera y relieve comparten selección. Las anotaciones del despliegue
identifican los bloques guardados y la cobertura por modelo. Las comprobaciones de descarga no acreditan precisión.

El simulador térmico muestra hasta ocho muestras separadas por tres horas. El cumplimiento del umbral en dos
muestras no garantiza continuidad entre ellas. El segundo simulador utiliza el escenario central de
`scripts/geo05_simulador.py` para una máquina a caudal elegido. Con 4 h, 5 l/s y 1500 m², el balance teórico da
72 m³ de agua, 138,4 kWh y 9 cm uniformes. La duración es una hipótesis del usuario. No se calcula a partir
de las muestras térmicas ni representa la producción de una estación.


## Rutas y previsión por estación

El motor pide AROME HD en dos bloques de 64 celdas y un bloque septentrional opcional de 48.
Si falla el norte, conserva la extensión anterior. En Pages, cuando falla la malla base, se aprovechan
las 48 horas de superficie de ICON-EU del mismo ciclo antes de reducirlas a pasos de 3 h.
No se suman valores instantáneos espaciados tres horas ni se rellenan huecos entre modelos.
El registro de fuentes del motor conserva el resultado original de AROME. La malla publicada declara
el modelo realmente usado. El verificador carga el motor JS y compara los archivos servidos con el paquete generado.

En Nieve y esquí, la tabla automática muestra la nieve prevista de ocho bloques consecutivos,
los extremos de temperatura y la racha máxima de las ocho muestras. Exige un ciclo de hasta ocho horas
incluida la edad de la caché. Los campos incompletos quedan sin cifra. El operador de cada estación
sigue siendo la fuente de aperturas, espesores y precios. Las consultas de más de 30 horas quedan excluidas
de las cifras operativas. Las muestras térmicas de madrugada pertenecen a la noche iniciada el día anterior.
