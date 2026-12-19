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
At most 10 HTTP attempts (two metadata and three point requests per
model), four seconds between attempts, no retries, global stop on 429.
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
station. GFS seamless comparison stays separate; adding an explicit
single-component GFS reference requires its own selector verification.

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
No es un promedio nativo ni una observación emparejada. El registro
original XEMA debe acreditar si la etiqueta marca inicio o fin del
intervalo antes de construir una media horaria con dos semihoras V
contiguas, unidades verificadas y sin duplicados. El catálogo primario
de columnas no se pudo inspeccionar; mantener observation_interval_verified=false.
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
