# A1.2b — Adquisición de evidencia instrumental

17-12-2026. **G1 PENDING**. Esta entrega no admite estaciones, no crea pronósticos ni observaciones en el ledger. Separa la comprobación de metadatos de la disponibilidad reciente por variable. Base: #210 integrado.

## Revisión documental (lectura de texto indexado; no bytes originales)

Fichas Météo-France accesibles durante la revisión (edición de la ficha, no confirmación de estado presente):

| Código | Ficha | Altitud | Hallazgo |
|---|---|---:|---|
| 09024004 Aston | 08/10/2025 | 1781 m | Plateau de Beille; clase de sitio T y lluvia 2, viento 3; obstáculo forestal E. |
| 66082004 Formiguères | 20/09/2024 | 1495 m | T, lluvia y viento clase 3; mástil 10 m consignado, no inferir altura del sensor actual. |
| 66202001 Targasonne | 03/04/2024 | 1600 m | Emplazamiento desde 13/04/2017; T, lluvia y viento clase 3. |
| 66067402 Puigmal | 17/04/2024 | 2471 m | Confirmación frente a otro inventario de 2461 m; altura instrumental pendiente. |
| 66204400 Canigou | 17/04/2024 | 2160 m | Ficha de nivosa; no presupone disponibilidad de RR1 ni racha. |
| 66194002 Serralongue | 26/02/2024 | 700 m | Emplazamiento desde 29/10/2013; T y viento clase 4, lluvia 3; árboles y sombras. |

URL por código: https://donneespubliques.meteofrance.fr/metadonnees_publiques/fiches/fiche_66202001.pdf (sustituir código). Cos y cinco reservas no accesibles mediante la revisión web; no equivale a cierre. Las capturas visuales de los PDF fallaron. No se asigna SHA de bytes ni se certifican alturas a partir del texto indexado. Las clases de sitio son exposición, no código QC de una medida.

Listado oficial XEMA https://www.meteo.cat/observacions/llistat-xema confirma en su versión consultada las cuatro coordenadas/altitudes del catálogo, estado operativo y altas: DP 22/05/2001, YA 22/03/2016, ZD 04/09/2014, Z3 03/11/1999. No demuestra QC, sensor ni historial completo de emplazamientos. Metadatos: https://analisi.transparenciacatalunya.cat/Medi-Ambient/Metadades-estacions-meteorol-giques-autom-tiques/yqwd-vj5e. Datos: https://analisi.transparenciacatalunya.cat/Medi-Ambient/Dades-meteorol-giques-de-la-XEMA/nzvn-apee ; confirma V válido, T pendiente. El [aviso legal](https://www.meteo.cat/wpweb/avis-legal/) distingue material libre y protegido; falta aclaración del alcance exacto del archivo de series. No se adquieren series XEMA/AEMET. La Molina AEMET 9585 sigue pendiente.

## Ejecución reproducible

`python src/ledger_station_evidence.py` consulta únicamente BASE/HOR (09/66) y las 12 fichas MF, una vez; el informe contiene hashes, horas, coordenadas de las estaciones y contadores agregados, sin valores de series ni originales. No se imprime contenido de errores remotos. El workflow A1.2b se ejecuta en PR que modifica el probe o por despacho manual; sin secretos, sin escritura en GitHub ni artifacts crudos.

`python src/ledger_station_evidence.py --private-dir /ruta/privada/nueva` conserva bytes comprimidos y PDF, más recibo en un directorio nuevo fuera del repo. El operador debe proteger el destino y realizar copia externa; esto no acredita G0. El probe compara 72 etiquetas UTC fijas terminando 48 h antes del reloj, margen de maduración provisional, no ventana escogida de los últimos datos. Umbral exploratorio ≥58/72 Q0/1 válidos únicos (80% redondeado hacia arriba). Registra duplicados, ausencia, negativos inválidos en RR y viento; no los sustituye por cero. Temperatura negativa es válida. FXI y FXI3S se contabilizan aparte; la tabla oficial usa exactamente FXI3S/QFXI3S en mayúsculas. No equivale a comprobar alturas, ventanas ni definición de racha. La hora más reciente no se presenta como tiempo de publicación.

La recepción del PDF queda BYTES_CAPTURED_UNREVIEWED; falta revisión del original y evidencia de alturas/datum/versión. Todos los candidatos permanecen pendientes. El manifiesto activo requiere decisiones por variable y revisión explícita; no se produce automáticamente por cobertura. No se inicia el burn-in ni campaña con esta muestra retrospectiva.
