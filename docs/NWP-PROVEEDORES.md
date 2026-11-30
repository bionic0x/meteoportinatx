# NWP-07 y NWP-08: ciclos contra proveedores y datos originales GRIB

**Estado (30-11-2026):** implementado y probado con datos reales en local. Solo lectura: no cambia los pesos, el
motor ni la web.

## 1. Validación de ciclos contra los proveedores (`scripts/provider_cycles.py`)

Compara el ciclo que declara Open-Meteo con lo que publica cada proveedor en su servidor abierto. Lo ejecuta
`nwp-proveedores.yml` dos veces al día, en solo lectura y sin secretos.

**Primera ejecución (OBSERVADO, 30-11-2026 ~15:30 UTC)**, en `docs/datos/nwp-proveedores/ciclos-20261130.json`:

| Modelo | Proveedor | Ciclo según Open-Meteo | Último completo en el proveedor | Estado |
|---|---|---|---|---|
| IFS ENS | ECMWF | 30-11 06Z | 30-11 06Z | **CONFIRMADO** |
| GEFS | NOAA (S3) | 30-11 06Z | 30-11 06Z | **CONFIRMADO** |
| GEPS | CMC | 30-11 00Z | 30-11 00Z | **CONFIRMADO** |
| ICON-EU-EPS | DWD | **06-10 00Z** | 30-11 12Z | **META_CONGELADO** |
| AIFS ENS, AIGEFS, MOGREPS-G | — | 30-11 06Z | — | SIN_COMPROBACION (ruta pública no verificada) |

Conclusión: el meta.json de Open-Meteo para ICON-EU-EPS está **congelado**, mientras que DWD publica con
normalidad. Para ese modelo, la fuente fiable del ciclo es DWD.

## 2. Conector directo DWD para ICON-EU-EPS (`scripts/dwd_icon_eu_eps.py`)

Descarga los **GRIB2 originales** de DWD Open Data y guarda cada fichero con su SHA-256: `t_2m`, `ps`, `qv` del
nivel 74 y los invariantes `clat`, `clon` y `hsurf`. Para cada punto toma la **celda más cercana**, sin corregir la
altitud, y calcula **Td** a partir de qv y ps, y **Tw** psicrométrica con ps. Necesita `eccodes`, que es opcional
y no hace falta en el CI.

**Prueba real** (ciclo 30-11 12Z, paso +12 h, 40 miembros; 52 MB de originales; resumen en
`docs/datos/nwp-proveedores/icon-eu-eps-dwd-2026113012-paso12.json`):

| Punto | Cota de la celda / pedida | T med | Td med | Tw med | Td recortada a T |
|---|---|---|---|---|---|
| Masella y La Molina (misma celda) | 1546 / 1600–2537 m | 0,8 °C | 0,8 °C | 0,8 °C | **37 de 40** |
| Font-Romeu | 1956 / 1800–2213 m | 0,7 °C | −11,3 °C | −3,4 °C | 0 |
| Les Angles | 1833 / 1600–2376 m | −0,8 °C | −5,3 °C | −2,7 °C | 0 |
| Formiguères | 1774 / 1700–2350 m | 0,1 °C | −4,7 °C | −1,7 °C | 0 |
| Porté | 2141 / 1600–2471 m | 0,1 °C | −17,4 °C | −5,0 °C | 0 |

Lectura y límites:
- Es la **primera Tw de ICON-EU-EPS** en el proyecto. Hasta ahora, este modelo no aportaba Tw (NWP-06).
- **Sesgo sin medir:** la humedad sale del nivel 74 (unos 10 m sobre el suelo) y la T, de 2 m. En Masella y
  La Molina, 37 de 40 miembros dan Td > T, compatible con niebla o nube baja. Se recorta Td a T y se marca;
  **no** se interpreta como dato fiable.
- **Una celda de ~6,5 km** representa a la vez la base y la cima. Open-Meteo baja la temperatura a la cota pedida;
  aquí no se corrige nada, y la diferencia de cota se registra. Contraste: Masella base da 0,8 °C aquí (celda a
  1546 m) frente a 0,1 °C en Open-Meteo a 1600 m.
- **Coste:** unos 55 MB por paso con los 40 miembros. 0–120 h cada 3 h son unos 2,2 GB por ciclo, viable en
  Actions pero no cada hora. Queda **fuera de la captura automática** hasta que el titular decida la frecuencia.
- Antes de usar esta Tw en nada cuantitativo hay que validarla frente a observación (T y HR horarias de XEMA y
  Météo-France).

## 3. Variables ausentes en AIGEFS y AROME HD

| Modelo | Ausente en Open-Meteo | Origen alternativo | Estado |
|---|---|---|---|
| **AIGEFS** | Td y HR (también la racha) | Los ficheros de superficie de NCEP solo traen U y V a 10 m, T a 2 m, PRMSL y precipitación (OBSERVADO, inventario NCO `aigefs.t00z.sfc.*`). El fichero de **niveles de presión** (`aigefs.t00z.pres.*`) trae **SPFH, TMP, HGT, U, V y VVEL en 13 niveles**, entre ellos 925, 850 y 700 hPa (OBSERVADO). | Td de la **atmósfera libre** a la cota de la estación por interpolación entre 850 y 700 hPa: es viable, pero **no** equivale a Td a 2 m bajo inversión. Propuesto, sin implementar. Ruta de descarga en AWS: UNKNOWN; NOMADS no respondió desde este entorno (sí desde Actions, por comprobar). |
| **AROME HD (1,5 km)** | Nieve y presión en superficie | Paquetes abiertos de Météo-France en data.gouv.fr (licencia Etalab 2.0). AROME 0,01°, paquete SP2: incluye **NEIGE** y **P(sol)**. AROME 0,025°, paquete SP2: **TD(2m)** y **Q(2m)** (descriptivo técnico de Météo-France, 02-01-2024). | Conector sin implementar. Unos 23 MB por hora y paquete en 0,01°. Propuesto como NWP-09. |

## 4. Siguiente trabajo propuesto

1. Validar la Tw de DWD frente a observación en 2–3 estaciones con T y HR (XEMA de La Molina y Cap de Rec) en una
   decena de casos, con protocolo congelado antes de mirar.
2. Conector de AROME 0,01° o 0,025° (paquetes SP1 y SP2) para nieve, presión y Td a 2 m.
3. Td de AIGEFS desde los niveles de presión, marcada como «atmósfera libre».
