# 0.7.0 · Criterios propuestos y corte de evidencia del 18 de diciembre

Base 56d2baf. Decisión actual **NO GO para uso operativo**. Mantener operational_release_ready=false. El titular decide la publicación tras revisar las siguientes evidencias. No confundir la entrega de software con la validación predictiva.

## Integridad y operación

- Exigir CI verde para el SHA candidato, pruebas 3.10 y 3.11 y navegación móvil y escritorio. Verificar el commit en Render y en SHA256SUMS.source.json de Pages, comprobar ambos core.json, la salud HTTP y la antigüedad de cada dominio. Registrar los fallos de proveedor como desconocidos. Revisar #248 y #256 con siete días de registros.
- #283. La ejecución 50275830808 restauró y verificó los hashes en un directorio limpio. El manifiesto conserva 18 artefactos. Hay 29 llamadas fetch en 15 workflows. Tres copias adicionales de vistas previas no tienen consumo directo. Repetir la restauración en un runner limpio ante cambios de semillas.
- Exigir diez operaciones programadas consecutivas con lectura posterior, verificación de hashes, restauración independiente y conteo de pares por variable. Separar el archivo privado RC3 del ledger A1 y del radar (#257). Hay cuatro recibos RC3 verificados en dos días. No acreditan continuidad cada seis horas.
- Mantener abiertos los controles de permisos #259 y el seguimiento de dos semanas #258 hasta cumplir sus criterios.

## Contraste meteorológico

Ciclo 17/12 18 UTC, captura privada 18/12. Mismo relieve, 235 horas futuras por punto. En Masella y La Molina faltan 800 y 750 hPa en IFS025. La distancia 850–700 hPa fue 1514–1606 m en las 240 muestras brutas de cada punto. Supera el máximo de 1500 m. A 2000 m la reproducción da 0/235 horas en ambos puntos para ECMWF y 235/235 para GFS seamless. En pistas ECMWF tiene 0/22325 y 0/14100 horas frente a cobertura completa GFS. Exigir niveles intermedios reales con T, HR y altura, o conservar NO_VERTICAL_COVERAGE. Nunca sustituir por cero ni extrapolar. No atribuir el resultado a GFS025.

[Prueba regional](https://github.com/bionic0x/meteoportinatx/actions/runs/50173164946), 20 cotas de 1600 a 2550 m. ICON-EU cubre 18/20 cotas de Masella y 15/20 de La Molina en 67 horas. AROME HD cubre 0/20 en ambos puntos en 64 horas. Captura experimental sin certificación independiente. [Piloto XEMA e ICON](https://github.com/bionic0x/meteoportinatx/actions/runs/50273777210) sin calibración. Repetir ciclos y verificar unidades, relieve, fecha de emisión y observación válida antes de promover modelos.

## Validación H10-RC1

- Congelar H9 y H10 antes de cada evento. Conservar configuración, fuente, lugar, hora de emisión, validez, recepción y hashes. Rechazar pares sin trazabilidad, duplicados y observaciones usadas para inicializar esa misma predicción.
- Exigir observaciones instrumentales de espesor (cm) y equivalente en agua (mm) con QC e incertidumbre. No deducir SWE de espesor sin una medición independiente de densidad. Emparejar sobre las mismas muestras a 24, 48 y 72 h según H10.6. Documentar exclusiones y denominadores por estación, evento y plazo.
- Publicar MAE, RMSE, sesgo, diferencia pareada H10−H9, cobertura de intervalos e incertidumbre por evento. Propuesta de promoción por variable y plazo: intervalo del 95 % por remuestreo de eventos independientes con límite superior de la diferencia de MAE inferior a cero. Predefinir tamaño muestral según potencia y mejora mínima antes de abrir la evaluación. Con muestra insuficiente, declarar inconcluso.
- XEMA del 18/12 05:13 UTC contiene 3886 filas, 21 validadas y cero pares. No hay puntuación de habilidad. Evaluar por separado Tw ≤ −2 y −4 °C con T/HR y presión verificadas. No inferir producción real de esas ventanas.
