# A1.2 — Inventario candidato de estaciones (2026-12-17)

Estado: **CANDIDATE / G1 PENDING**, sin captura nueva ni estaciones admitidas.
Base: 787de2b148f0cfbc92e6a65fc27620f749f5ef76. Se reutilizan las evidencias GEO-07, no se inventan alturas de sensores ni vigencias.

El fichero [stations.candidates.v1.json](datos/ledger-a1/stations.candidates.v1.json) fija 17 candidatos, no el manifiesto activo `stations.v1.json`. 7 MF y 4 XEMA primarios; 5 MF y La Molina AEMET en reserva. Selección física: cubeta norte/sur, montaña y controles de baja cota. Malniu se incluye aunque no tenga cobertura histórica de viento; Puigmal/Canigou y Tosa no tienen precipitación histórica. Porté, Les Angles y Galinera quedan en reserva por escasez histórica horaria, no porque se haya probado su cierre. No extrapolar a Andorra o al oeste ampliado por #207.

Los porcentajes de GEO-07 (2015–2025) son disponibilidad de registros, no QC ni vigencia actual; "viento" no significa racha máxima. El catálogo conserva los hashes de los ficheros históricos, no atribuye esos hashes a fichas originales de estación. Si divergen altitudes entre inventarios (p.ej. Puigmal), resolver con ficha y emplazamiento actual antes de activar. La Molina usa coordenadas DMS del inventario AEMET mensual solo como candidato; no prueba acceso convencional.

## Admisión por estación y variable

1. Confirmar ficha oficial, versión de emplazamiento, coordenadas, datum, fechas de vigencia, altura y exposición del sensor; guardar bytes/hash.
2. Confirmar permisos y condiciones del producto exacto y del almacenamiento privado. MF BASE/HOR declara Licence Ouverte 2.0; XEMA y AEMET quedan pendientes de la condición de reutilización exacta en A1. PORTUS excluido.
3. Confirmar códigos, unidades y extremos de ventanas del diccionario actual. MF T/QT instantánea y RR1/QRR1 hora previa según adaptador existente; Q 0/1, no 9/2. FXI/FXI3s no intercambiables.
4. XEMA 32 media semihoraria, 35 precipitación, 50 racha según conector actual. V solamente como regla propuesta; T pendiente. No convertir media en instantánea. Dos medias semihorarias permiten una media horaria, no una T instantánea; introducir estrato MEAN en un PR compatible con el ledger y con pronóstico equivalente antes de usarlo. SUM y MAX requieren dos mitades válidas, únicas y consecutivas y convención temporal acreditada; no interpolar ausencias. Confirmar altura de anemómetro por estación.
5. AEMET 9585: confirmar disponibilidad de observación convencional, claves, QC y ventanas; serie mensual no sustituye hora.
6. Muestrear 72 h recientes, esperar maduración según fuente, medir disponibilidad y QC por variable (objetivo ≥80% propuesto); conservar duplicados/revisiones y fechas de publicación. Ningún fallo significa cero.
7. Emitir manifiesto activo distinto, inmutable y firmado por hash, con versiones, evidencia de licencia y QC. El catálogo de candidatos nunca puede iniciar G1.

Auditoría offline: `python src/ledger_station_catalog.py`. Comprueba hashes, coordenadas, duplicados y devuelve bloqueantes por estación/variable. No solicita datos ni crea registros del ledger. Próxima entrega: capturar fichas y muestras autorizadas, resolver versiones y preparar manifiesto activo, más pruebas de agregación XEMA. A1.3 no debe consumir candidatos como estaciones admitidas.

Referencias oficiales: [MF HOR](https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-horaires), [fichas MF](https://www.data.gouv.fr/datasets/fiches-dinformations-sur-les-stations), [XEMA](https://www.meteo.cat/wpweb/serveis/dades-obertes/), [método XEMA](https://www.meteo.cat/wpweb/divulgacio/equipaments-meteorologics/estacions-meteorologiques-automatiques/xarxa-destacions-meteorologiques-automatiques-xema/informacio-sobre-les-dades-meteorologiques-de-les-ema-que-es-mostren-al-web/), [AEMET API](https://opendata.aemet.es/dist/).
