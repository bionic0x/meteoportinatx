# ALP · station-aligned prospective profile pilot

19 Dec 2026. Existing regional pilot requested resort coordinates, not
instrument coordinates. The current Forecast Ledger 3 km radius excludes
all XEMA observation stations in scripts/alp_xema.py:

| XEMA | Nearest regional requested point | Distance km |
|---|---|---:|
| DP Das | Masella | 4.866 |
| Z3 Malniu | Masella | 16.310 |
| Z9 Cadí Nord | Masella | 16.494 |

Great-circle distances calculated offline from the pinned requested points
in the regional capture and current XEMA station configuration. In the
frozen GFS seamless six-point capture, nearest distances are 4.866,
10.132 (Porté), 16.494 km respectively. Returned grid cell proximity
does not make the requested sites interchangeable.

No mature pairs are claimed: earliest common label 18 Dec 14 UTC
would reach a conservative 48 h maturity gate on 20 Dec 14 UTC.
The existing sample also fails the spatial gate. The 48 h gate is
a research minimum, not a guarantee of V/QC or provider validation.

New separate opt-in manual main-only pilot targets the exact three
configured XEMA locations with ICON-EU and AROME standard, same
known public selectors and metadata identifiers as the regional pilot.
At most 10 HTTP attempts by default (two metadata and three point
requests per model); opt-in GFS025 adds five attempts, maximum 15.
Four seconds between attempts, no retries, global stop on 429.
Private archive quota checked before acquisition, raw objects and
manifest content-addressed, readback required; no public raw upload.
No schedule, new secrets, payment or operational change.

Use raw provider grid with elevation=nan, interpolate only within
existing column QC and 1500m gap at the configured station altitude.
No extrapolation, no invented missing temperatures. Future labels
strictly after each download; each retains a 48h maturity timestamp.
Metadata before/after confirms stability only, not provider cycle
attestation. Unavailable or changed runs cannot be promoted. This
is a prospective-input capture, NOT an activated ledger campaign.
Temperature and dewpoint are model values at the station altitude;
no scoring or wet-bulb observations. XEMA pressure reference and
instantaneous-versus-averaged temperature/time semantics must be
confirmed independently before matching. Verify station metadata
history and actual observation QC V; reject ambiguous pairs.
No expansion of radius or substitution of an observation by another
station. GFS seamless comparison stays separate. The Open-Meteo source
maps ncep_gfs025 to the individual GfsDomain.gfs025 reader:
https://github.com/open-meteo/open-meteo/blob/main/Sources/App/Controllers/ForecastapiController.swift
Verified 19/12/2026; actual single-runs endpoint, availability and
vertical coverage remain untested. Optional include_gfs=false by default.

Workflow PR runs offline tests only. A successful PR job does not
mean any forecast was captured. After merge, launch manually from
main with existing GDRIVE_ARCHIVE opt-in. Confirm private receipt
before using the new data. No skill or operational certification.


## Contrato temporal y congelación antes de la validez

Fuentes verificadas el 19/12/2026:
- Meteocat, generación de datos SH como promedio de 30 valores minutales:
  https://www.meteo.cat/wpweb/divulgacio/equipaments-meteorologics/estacions-meteorologiques-automatiques/xarxa-destacions-meteorologiques-automatiques-xema/informacio-sobre-les-dades-meteorologiques-de-les-ema-que-es-mostren-al-web/
- Meteocat, registro en Temps Universal:
  https://www.meteo.cat/wpweb/serveis/sollicitud-de-serveis/peticio-de-dades-meteorologiques/
- Open-Meteo, temperatura horaria instantánea:
  https://open-meteo.com/en/docs

La media de dos temperaturas instantáneas de horas consecutivas
es una aproximación trapezoidal al promedio horario (evolución
lineal supuesta). Se archiva aparte como temperature_mean_estimate_c,
native_mean=false, intervalo [inicio, fin) y maduración 48h después
del fin. Huecos, ausencia de valores y horas duplicadas no se rellenan.
No es un promedio nativo ni una observación emparejada.

**Actualización documental 19/12/2026:** el catálogo oficial primario
https://analisi.transparenciacatalunya.cat/Medi-Ambient/Dades-meteorol-giques-de-la-XEMA/nzvn-apee/data_preview
define DATA_LECTURA como fecha/hora inicial de lectura en TU,
CODI_BASE=SH como semihoraria y CODI_ESTAT=V como válida.
Se verifica así la semántica general de la etiqueta, no la calidad
de una observación concreta. El nuevo reductor combina exactamente
las etiquetas h:00 y h:30 del mismo instrumento, variable 32,
metadato Temperatura/°C, base SH, estado V, valores finitos en rango
y sin duplicados. Se requieren 48h desde el final del intervalo.
No se desplazan etiquetas ni se imputan muestras. La salida sigue
siendo un candidato observacional, no un par validado. Se mantiene
observation_interval_verified=false en el recibo de captura hasta
verificar los intervalos reales y los metadatos de cada instrumento.

Contraste local del reductor equivalente sobre el ZIP privado
XEMA 17306563302, SHA-256
8583b442e771b9cc8861f8b8cdb42564fd785538159d605c8ebe8034868c87af:
CRC y hashes de variables y dos ficheros DP verificados.
Corte de auditoría fijado 19/12/2026 13 UTC:
- Das 1–8 enero: 168/168 horas con dos semihoras V.
- Das 11–18 diciembre: 24/168 válidas, 133 desconocidas, 11 sin madurar.
No son previsiones emparejadas ni muestra climatológica. No se
publican datos originales; no se necesita otra consulta XEMA.
Los tests PR usan datos sintéticos, no el archivo privado.
No promediar Tw como si fuese función lineal de T/HR/P.

Después del readback del manifiesto se registra un segundo recibo
inmutable con hash, reloj UTC del runner, identidad de ejecución y
commit. Solo cuenta candidatos cuya hora inicial sea estrictamente
posterior al readback, con metadatos de ciclo estables, temperatura
válida y estación capturada. Los demás no se eliminan del original.
Este es un filtro necesario, no certificación del tiempo externo:
para el contraste prospectivo se exige adicionalmente verificar la
finalización exitosa del workflow y su recibo antes del inicio de
la validez, y comprobar identidad y metadatos de estación.
El reloj del runner y sus variables no son una firma temporal.
No se inicia la campaña formal ni se declara skill, presión
observacional certificada o producción de nieve.


## Same-payload wind preparation / viento en el mismo payload

Part of #399 and #376. Add wind_speed_10m and wind_direction_10m to
the existing station profile request with wind_speed_unit=ms.
No additional HTTP attempts or new workflow, default cap remains 10
(15 with explicit GFS opt-in). The provider may account for extra
variables in its weighted quota; call-count equivalence is not a
claim of unchanged provider billing or service quota. Live compatibility
has not been verified. No retry or secondary request for missing wind.

Record only finite native grid wind in m/s (explicit km/h conversion
if returned), origin direction in degrees, with bounds and missing
values UNKNOWN. Zero speed is valid; missing data are not zero.
Record the number of available future wind endpoints and the intersection
with valid vertical temperature endpoints, sharing the exact same
raw source hash. The archive eligibility receipt format and existing
historical capture contract remain unchanged. No direction averaging,
no local wind or Sx correction, no inferred gusts, and no M2 result.
Existing archived profiles must not acquire retrospective wind.
Require reviewed station terrain and same original payload before
using the existing RC4-M2 wind preparation. Synthetic tests only.
