# Inventario técnico de sistemas de innivación (v0.2, 30-11-2026)

**Cambio respecto a la v0.1:**
- se incorpora un informe externo de investigación aportado por el titular;
- se **verifican sus cifras clave** con fuentes enlazadas;
- se corrige una de sus afirmaciones;
- lo que no se ha podido comprobar se marca como **PENDIENTE**.

Datos en `docs/datos/innivacion/agregados-20261130.csv`, con la clase de evidencia, la URL y la fecha de cada
fila.

## 1. Cifras verificadas (OBSERVADO en la fuente, 30-11-2026)

| Dominio | Dato | Clase | Fuente |
|---|---|---|---|
| **Masella** | **587 cañones**; 53 km con nieve producida; 935 m de desnivel (1600–2535 m) | A (ficha oficial) | masella.com, ficha técnica |
| Masella | Nuevos cañones en La Tosa, La Pleta y el Bosc d'Alp (2026-27): hasta −25 % de energía y +30 % de nieve cerca del límite de funcionamiento | B (declaración del operador) | Nevasport, noviembre de 2026 |
| **Grandvalira** | **6.250 m³/h** de agua tras la sala de bombas 3 y la sala del llac del Vaquer, que equivale a **795 cañones simultáneos** | A (operador, vía prensa) | Diari de la Neu y RàdioSeu, noviembre de 2026 |
| Ordino Arcalís | 350 → **950 m³/h** | A (operador, vía prensa) | RàdioSeu |
| Pal Arinsal | **1.640 m³/h** (+15 %) | A (operador, vía prensa) | RàdioSeu |
| Grandvalira Resorts | +22 % de capacidad instantánea; 66 % de los dominios cubiertos | A | Prensa 2026 y dossier 2025-26 |

**Importante:** 795 es la capacidad **simultánea**, no el número total de cañones instalados. Una cifra antigua
de foro técnico (~1.150 cañones en Grandvalira, sin fecha) queda como clase C, sin verificar.

## 2. Ciencia: el Laboratori de la Neu de La Molina

- **Proyecto:** ICMAB-CSIC, FGC y TechnoAlpin. Producen nieve con feldespato como núcleo de hielo en un Snow
  Laboratory en La Molina.
- **EGU General Assembly 2026:** Verdaguer, Canet y Rodríguez, *Field Studies of Feldspar-Assisted Snowmaking:
  Effects on Snow Volume, Density, and Reflectivity*, DOI 10.5194/egusphere-egu26-11937. Es un resumen: **no**
  publica una curva de mejora aplicable a otras estaciones.
- **Canet et al., 2026:** *Atmospheric Chemistry and Physics* 26, 5635–5652, DOI 10.5194/acp-26-5635-2026.
  Estudian seis polvos de feldespato y perthita, con inicios de congelación de −2 a −4 °C en suspensiones
  concentradas y diferencias marcadas según composición y microtextura. **El feldespato no es un aditivo
  homogéneo con una eficacia fija.**
- **Corrección al informe externo:** el informe dice que no hay evidencia de participación de la Universitat de
  Barcelona. Sin embargo, **Maite Garcia-Valles (UB)** figura como coautora del artículo de ACP y el depósito de
  la UB lo aloja. La UB participa **al menos** en esa línea de microfísica; el socio científico principal del
  proyecto sigue siendo el ICMAB-CSIC.
- **Cifras divulgativas** (CNN, 2024; laboratorio, no campo): ~30 % menos de energía y producción a 1–1,5 °C más.
  **No** se usan como coeficientes.

## 3. Pendiente de verificar (del informe externo; sin fuente comprobada aquí)

| Afirmación | Estado |
|---|---|
| La Molina: más de 450 cañones (licitación de FGC) y una concesión de 323.500 m³/año | PENDIENTE |
| TechnoAlpin: arranque en torno a Tw = −2,5 °C, y +1 °C de Tw necesario por cada ~4 °C más de temperatura del agua | PENDIENTE (dato de fabricante: clase B) |
| Guía WMO/FIS 2026 con −2,5 °C como umbral práctico | PENDIENTE |
| 573 cañones en OSM en toda Andorra (agosto de 2026) | **VERIFICADO** el 30-11-2026 con un recuento propio en Overpass: 573, ninguno etiquetado como ventilador o lanza (clase C) |
| Fichas de modelos (TT10, TR10, TL4/TL8, Titan, Ventus, EOS, Folk, IZO°) | PENDIENTE, y siempre como `manufacturer_claim` (clase B) |

## 4. Capa preliminar de OpenStreetMap
`scripts/osm_snow_cannons.py` y el workflow manual `osm-snow-cannons.yml` cuentan los objetos
`man_made=snow_cannon` de Andorra y de la caja del Pirineo oriental. La capa es **clase C**: no garantiza que estén
todos, y los cañones móviles no deberían figurar como fijos. **No** es el inventario de ninguna estación. ODbL.

## 5. Modelo de datos (`docs/datos/innivacion/esquema.json`)
Tres tablas:
- `snowmaking_assets`: cañón, sector, posición, tipo, fabricante y modelo, presión, caudal y potencia;
- `snowmaking_hydraulics`: balsas, salas de bombas, tuberías e hidrantes, con sus dependencias;
- `snowmaking_performance`: puntos de curva Tw → caudal, densidad, volumen y kWh.

Cada registro declara su clase de evidencia:
- **A**: inventario oficial o telemetría;
- **B**: fabricante (`manufacturer_claim`);
- **C**: OSM u ortofoto validada;
- **D**: inferencia visual.

Ver un modelo en una foto **no** lo asigna a todo un sector.

## 6. Solicitudes (las envía el titular)
- **Masella y Grandvalira:**
  - inventario GIS de hidrantes y cañones (identificador, fabricante, modelo y año, fijo o móvil, caudal y presión,
    pista y sector, balsa y sala de bombas);
  - curvas de puesta en servicio por Tw;
  - límites hidráulicos simultáneos;
  - si existe, una exportación SCADA anonimizada.
- **FGC (La Molina):**
  - los datos comparativos del Laboratori de la Neu (agua, densidad, volumen, reflectancia y condiciones) con su
    protocolo;
  - el inventario de La Molina.
- **TechnoAlpin, DEMACLENKO y MND:** curvas **certificadas** de caudal y producción según Tw, temperatura del agua,
  presión y calidad, con potencia por etapa, condiciones de ensayo y error instrumental. No catálogos.

La plantilla general está en la v0.1 de este documento (historial de git) y en `SOLICITUDES-ACCESO.md`.


## 7. Fichas de fabricante verificadas (GEO-05, 30-nov-2026)

Tabla completa con URL, versión, unidades y condición nominal: `docs/datos/innivacion/fichas-fabricantes.csv`. Toda fila es clase B con `manufacturer_claim=si`: describe la máquina en condiciones del fabricante, no la producción en pista.

Hallazgos:
- **TechnoAlpin TR9/TR10/TT10** (folleto 09.2026; TT10 10.2021): rango de funcionamiento −25 ÷ +2 °C, presión 8 ÷ 40 bar, potencia de turbina + compresor 18,3/21,8/22 kW medida a tensión nominal, 1.500 m y 0 °C. **No publican caudal de agua ni producción de nieve.**
- **TechnoAlpin TL8** (lanza): 15–60 bar y 8 escalones, según una copia de la ficha en un expediente público de terceros. Verificación parcial.
- **DEMACLENKO Titan 4.0**: 8–50 bar, caudal máximo 12 l/s, 120 m³/h de nieve y 18,5 kW de ventilador. Son máximos sin condición declarada en el extracto, que se leyó por buscador porque robots.txt impide la descarga directa. Verificación parcial.
- **MND PEAK+**: 310 boquillas, desde 8 bar. Caudal no publicado y sin ficha descargable. El manual SUFAG 02/2015 sigue PENDIENTE.

Consecuencia: el simulador hidráulico (E4) no puede tomar caudales TechnoAlpin ni MND de ficha. Esos caudales son parámetro de escenario explícito o UNKNOWN. Los máximos de DEMACLENKO solo valen como cota superior.
