# Solicitudes de acceso a datos (estado a 1-12-2026)

| Fuente | Para qué | Qué falta | Quién | Plantilla o guía |
|---|---|---|---|---|
| **Clima y Nieve Pirineos** | HR, históricos, coordenadas y metadatos (P1) | Respuesta del operador | Titular | `docs/OBS-SOLICITUDES.md` §2 |
| **MeteoCadí** | Permiso, licencia y metadatos | Respuesta del operador | Titular | `docs/OBS-SOLICITUDES.md` §3 |
| **Estaciones de esquí** | Inventario de innivación y registros de producción (GEO-05) | Respuesta de cada estación | Titular | `docs/INNIVACION-INVENTARIO.md` §3 |
| **Copernicus CDS** (ERA5, CERRA y SEAS5) | Climatología, reanálisis regional y estacional | Cuenta, aceptación de licencias y clave | Titular | §1, a continuación |

## 1. Copernicus Climate Data Store (paso a paso; ningún paso pasa por el chat)

1. Crear una cuenta en el Climate Data Store (CDS) con el correo del titular.
2. Entrar en la página de cada conjunto y **aceptar su licencia** (se hace una vez por conjunto):
   - *ERA5 hourly data on single levels* y *ERA5 hourly data on pressure levels*;
   - *CERRA sub-daily regional reanalysis data for Europe on single levels*;
   - *Seasonal forecast daily and subdaily data on single levels* (SEAS5).
3. Copiar la **clave personal del API** desde el perfil y guardarla:
   - en tu máquina: `~/.cdsapirc`, con `url:` y `key:`, y permisos 600;
   - en GitHub (si se automatiza): `gh secret set CDSAPI_KEY`, pegando el valor cuando lo pida.
4. Comprobación: `python scripts/geo07_cds.py plan --out /tmp/plan` y después
   `python scripts/geo07_cds.py run --plan /tmp/plan/… --dest … --max 1` (GEO-07, ya en `main`). Sin
   `~/.cdsapirc` ni `CDSAPI_KEY`, `run` se detiene con «sin credenciales del CDS» y no descarga nada.

**Bloqueo actual:** sin la clave del titular no hay ninguna descarga de CDS. ERA5-Land por el sidecar existente
no depende de esto.
