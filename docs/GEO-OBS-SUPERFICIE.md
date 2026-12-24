# Piloto de superficie: temperatura (LST) y albedo

**Experimental.** No es un aviso, no está validado físicamente y no alimenta ningún producto. A 24-12-2026 **no se ha descargado ningún archivo protegido**: solo existen el código, las pruebas sintéticas y una selección congelada.

## Qué se elegirá y por qué no se puede elegir a posteriori

El manifiesto [`nasa-surface-pilot-20261224.json`](datos/geo-obs/nasa-surface-pilot-20261224.json) fija los granules exactos. El código lleva la huella SHA-256 de esa selección: cambiar una fecha, un dominio o un umbral hace fallar la carga.

- **Fechas, en este orden:** 1 de febrero de 2014, 2015, 2016 y 2017.
- **Productos:** VNP21 v002 (L2, 750 m nominales, pasada diurna), MCD43A3 v061 y MCD43A2 v061 (500 m nominales, tesela h18v04).
- **Dominios:** las nueve estaciones (Masella, La Molina, Grandvalira, Ordino Arcalís, Pal Arinsal, Font-Romeu, Les Angles, Formiguères y Porté-Puymorens) son su límite OSM versionado. Weissfluhjoch, que no es una estación de esquí en esos datos, es un disco de 1,5 km alrededor del punto de medida.
- **Píxeles de un dominio:** los píxeles nativos cuyo centro cae dentro. La misma regla vale para todos.
- **Cobertura exigida:** al menos el 50 % de los píxeles de Weissfluhjoch y el 50 % de media simple en las nueve estaciones. Los rellenos cuentan en el denominador. Una estación sin ningún píxel nativo impide aprobar la fecha.
- **Mínimo para publicar valores:** 4 píxeles nativos y el 50 % admitido en ese dominio. Una estación más pequeña cuenta en la media de cobertura, pero queda `UNKNOWN` y sin valores.
- **Decisión:** la primera fecha que cumple, por separado para LST y para albedo. Si ninguna cumple, el resultado es `UNKNOWN` y no se amplía la búsqueda.

La regla se construyó con metadatos de catálogo (CMR): identidad, fecha, huella, bandera de día y tamaño. El primer borrador usaba el 15 de febrero. Se cambió porque en 2016 Weissfluhjoch quedaba fuera de la huella según el cálculo plano del script. El 1 de febrero es una fecha en la que cada año de 2012 a 2017 tiene exactamente un granule diurno que cubre los diez dominios. Durante la exploración se vio el porcentaje de QA de tesela de un solo MCD43A2 (15-03-2017), que no está en la selección. No se consultaron valores de LST ni de albedo.

### Recongelación del 24-12-2026

La primera selección (huella `cba326b6…9920`) usaba discos de 1,5 km alrededor de los puntos de `src/pirineo_orografia.json`. Se midieron contra los límites de `docs/datos/innivacion/osm/` y **los nueve puntos caen fuera de su polígono**. La segunda columna es la parte del disco que quedaba dentro:

| Estación | Punto fuera por | Disco dentro | Celdas MODIS del límite |
|---|---:|---:|---:|
| Masella | 11 m | 35 % | 32 |
| La Molina | 306 m | 20 % | 24 |
| Grandvalira | 79 m | 17 % | 107 |
| Ordino Arcalís | 168 m | 23 % | 14 |
| Pal Arinsal | 604 m | 6 % | 19 |
| Font-Romeu | 1577 m | 0 % | 34 |
| Les Angles | 264 m | 23 % | 30 |
| Formiguères | 2825 m | 0 % | 11 |
| Porté-Puymorens | 815 m | 3 % | 17 |

Ahora se usa el polígono en todas. No se recurre a discos para las pequeñas porque volverían a medir terreno de fuera. La huella nueva es `1fbbf8d614ddc6b0d7424f002d9c32f8cad830db67eb0314e87e417996b96a93`. Fechas y granules son **los mismos**: se comprobó de nuevo en CMR que cada huella contiene la caja completa de los diez dominios. El cambio se decidió solo con geometría, sin consultar valores ni QA.

Con la geometría de la órbita se estima que Formiguères (2,2 km²) tendrá unos 3 píxeles de LST, así que probablemente quedará `UNKNOWN` en esa línea. Ordino Arcalís y Porté-Puymorens rondan el mínimo.

El manifiesto y el recibo guardan, por dominio, el archivo del límite, su SHA-256, el identificador OSM, la fecha de consulta y la licencia. Si el archivo cambia, la ejecución falla. Límites: © OpenStreetMap contributors, [ODbL](https://opendatacommons.org/licenses/odbl/1-0/).

## Contrato de decodificación

Fuente principal: metadatos oficiales de variables (UMM-Var) de la NASA, consultados el 24-12-2026 en `https://cmr.earthdata.nasa.gov/search/variables.umm_json`, asociados a las colecciones [VNP21](https://cmr.earthdata.nasa.gov/search/concepts/C2545314550-LPCLOUD.umm_json), [MCD43A3](https://cmr.earthdata.nasa.gov/search/concepts/C2278860820-LPCLOUD.umm_json) y [MCD43A2](https://cmr.earthdata.nasa.gov/search/concepts/C2343116525-LPCLOUD.umm_json).

| Campo | Regla | Estado |
|---|---|---|
| `LST` | × 0,02 K; relleno 0; válido 7500–65535 | CONFIRMADO (CMR) |
| `LST_err` | × 0,04 K; relleno 0 | CONFIRMADO (CMR) |
| `View_angle` | × 0,5°; relleno 255; válido 0–180 | CONFIRMADO (CMR) |
| `oceanpix` | 0 tierra, 1 agua, 2 agua interior | CONFIRMADO (CMR) |
| `QC` bits 0–1, 2–3 y 4–5 | calidad obligatoria, calidad L1B y nube; se exige 00 en los tres | PARCIAL: extractos de buscador |
| `QC` bits 6–15 | iteraciones, opacidad, MMD, precisión de emisividad y de LST; no deciden la admisión | PARCIAL: extractos de buscador |
| `Albedo_BSA_*`, `Albedo_WSA_*` | × 0,001; relleno 32767 | CONFIRMADO (CMR) |
| `BRDF_Albedo_Band_Mandatory_Quality_*` | 0 inversión completa; 1 inversión de magnitud; relleno 255. Se exige 0 | CONFIRMADO (CMR) |
| `BRDF_Albedo_Band_Quality_Band1–7` | 0 y 1 inversión completa; 2 y 3 magnitud; 4 relleno. Se exige 0 o 1 | CONFIRMADO (CMR) |
| `BRDF_Albedo_LandWaterType` | 1 tierra; se rechaza el resto | CONFIRMADO (CMR) |
| `Snow_BRDF_Albedo` | 0 sin nieve, 1 nieve, 255 relleno; se informa, no filtra | CONFIRMADO (CMR) |
| `BRDF_Albedo_ValidObs_*` | un bit por día; bit 0 = primer día; 0 = relleno | PARCIAL: CMR confirma tipo y relleno; el orden de bits, un extracto de buscador |
| `BRDF_Albedo_LocalSolarNoon` | ángulo cenital solar; válido hasta 90° | PARCIAL: CMR solo confirma significado y relleno |
| `BRDF_Albedo_Uncertainty` | × 0,001; relleno 32767 | Escala CONFIRMADA (CMR); significado PARCIAL |
| Ventana de 16 días, fecha del nombre = noveno | se comprueba en CMR y dentro de los archivos | CONFIRMADO (CMR) |

**Lo PARCIAL no se ha leído en el documento original.** `lpdaac.usgs.gov` respondió 503 y `www.earthdata.nasa.gov` 403 el 24-12-2026; LAADS no está abierto en el entorno. Los extractos proceden de la [guía VNP21 V2](https://lpdaac.usgs.gov/documents/1662/VNP21_User_Guide_V2.pdf), la [especificación de VNP21](https://ladsweb.modaps.eosdis.nasa.gov/filespec/VIIRS/1/VNP21) y la [de MCD43A2](https://ladsweb.modaps.eosdis.nasa.gov/filespec/MODIS/61/MCD43A2). Conviene leer sus tablas de bits antes de autorizar: las tres parejas de `QC` que filtran deciden qué fecha se elige. Los umbrales en kelvin de la precisión de LST difieren entre versiones, así que solo se conserva el código.

Los nombres internos, los atributos y los metadatos incrustados de los archivos tampoco se han comprobado con un archivo real. Si una escala o un relleno presentes contradicen la tabla, la lectura falla; si el atributo falta, se anota.

## Límites que no se deben perder

- **La selección favorece días despejados.** Además, la nieve confundida con nube puede excluir justo zonas nevadas. La fecha elegida no representa el invierno.
- **La media de las nueve estaciones puede aprobar una fecha con alguna estación sin ningún píxel válido.** Esa estación queda UNKNOWN y debe mostrarse así.
- **Solo vale el primer intento de cada ejecución.** Para revocar, `authorized` vuelve a `false`; reejecutar una ejecución antigua no descarga nada.

- `LST_err` es la estimación del propio algoritmo, no un error medido aquí.
- `BRDF_Albedo_Uncertainty` describe el muestreo angular de la inversión. **No es la incertidumbre del albedo**, que queda `UNKNOWN`.
- El albedo combina 16 días con más peso en el noveno: no es instantáneo. BSA y WSA son dos supuestos de iluminación, no el albedo real del momento.
- VNP21 aporta aquí el intervalo del granule (6 minutos), no la hora de cada píxel. En el borde de la pasada el píxel es mayor y algunas líneas vienen eliminadas; cuentan como ausencia.
- Un límite OSM describe el perímetro cartografiado, no la superficie nevada ni las pistas. Dentro se mezclan laderas, bosque y pistas, y un píxel con el centro dentro también recoge terreno de fuera.
- VNP21 terminó con S-NPP el 2 de noviembre de 2026: el piloto es histórico y no se puede prolongar con este producto.

## Autorizar y ejecutar

1. El titular revisa este documento y las tablas de bits.
2. Cambia en el manifiesto `"authorized": true` y rellena `"authorization_reference"` con el enlace a su decisión.
3. Las variables `GDRIVE_ARCHIVE` y `NASA_NATIVE_ACQUIRE` deben valer `activo`. La segunda también habilita `provider-nasa-native.yml`.
4. La fusión en `release/0.8.0-dev` lanza [`provider-nasa-surface.yml`](../.github/workflows/provider-nasa-surface.yml), que solo reacciona en push a cambios del manifiesto.

El peor caso son 12 archivos y unos 780 MB según CMR, con un tope de 128 MiB cada uno. Se para en cuanto una fecha cumple. Un fallo de red termina en `UNKNOWN`: sin reintento en la descarga y sin saltar a otra fecha. CMR no publica suma de control para estos granules; la integridad se apoya en el tamaño, la firma del formato y el SHA-256 propio calculado tras la descarga.

La restauración va en otro trabajo, sin credencial de NASA: lee solo de Drive, repite la decodificación y exige un recibo idéntico. Usa el mismo código, así que prueba la conservación y la repetibilidad, no una implementación independiente.
