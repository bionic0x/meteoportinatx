# Consolidación de ramas en `main` · 15-12-2026

**Alcance:** inventario de todas las ramas remotas, integración del trabajo que faltaba en `main`, depuración de
lo integrado y una capacidad nueva y experimental (NWP-EVO). Se entrega en el PR #156 y no se fusiona sin decisión
del titular. **No se borra ninguna rama:** borrarlas es irreversible y lo decide el titular.

## 1. Inventario

Datos de `git fetch` a las 08:40 UTC.
- **Método:**
  - `git rev-list origin/main..<rama>` cuenta los commits que no están en la historia de `main`;
  - `git cherry` detecta si son equivalentes a algo ya fusionado;
  - además se consultó el estado de cada PR por la API de GitHub, y se hizo una prueba de cherry-pick cuando quedaban
    dudas.
- **Cifras:** hay 121 referencias remotas. Sin `main` ni `HEAD` quedan 119 ramas, más esta rama de trabajo y
  `claude/relieve-fase2` (PR #157), que es posterior.

| Grupo | Ramas | Estado |
|---|---|---|
| Contenidas en `main` | ~89 | Nada que hacer |
| Con commits fuera de la historia de `main`, pero con el PR fusionado por squash o rebase | 24 de nov. 2026 (`codex/*`, `feat/*`, `fix/*`, `infra/*`, `ops/*`, `docs/*`, `deploy/*`, `integration/*`, `research/*`) | Contenido ya en `main` (OBSERVADO con `git cherry` y PR) |
| Commits huérfanos antiguos: `geo07-fase01`, `sepi-ek-01`, `sepi-f04-climatologia`, `sepi-protocolo` | 4 | Ya incorporados o superados en `main` (verificación independiente) |
| `claude/relieve-f3-carreteras`, `claude/temporadas-analogas-nieve` (PR #153 y #154) | 2 | Se fusionaron en `main` mientras duraba esta tarea. Esta rama fusiona `main` |
| `claude/temporadas-analogas-nieve` @4ef69ba | 1 commit | **Se empujó después de fusionar su PR y faltaba en `main`.** Se recupera aquí |
| `claude/relieve-revision` @0a457b3 | 1 commit | **También faltaba en `main`.** Lo recupera otra sesión en el PR #157 (`claude/relieve-fase2`), así que no se duplica aquí |

## 2. Depuración

La revisión independiente del código fusionado (perfil `engineering-code-reviewer`) encontró varios fallos. `main`
corrigió parte de ellos en paralelo (8412e81). Donde coinciden, se queda la versión de `main` y solo se añade lo que
faltaba.

| ID | Fallo | Estado |
|---|---|---|
| R1 | F3-C: precipitación ausente tratada como 0 | Lo resuelve `main` (hora sin precipitación = UNKNOWN) |
| R2 | Periodo observado más largo que la emisión (total o suma parcial) | **Corregido aquí** (`f3_verificar.py`); fallaba en `main` |
| R3 | Variantes A, B y bruto puntuadas sobre filas distintas | **Corregido aquí**; fallaba en `main` |
| R4 | Contraste de cubeta con emisiones posteriores a las 17 UTC | Lo resuelve `main` |
| R7 | `round(None)` en temporadas | Lo resuelve 4ef69ba (`redondear`); se extiende a la correlación de La Molina |
| R8 | Clave de AEMET en todo el job y reenviada a la URL de datos | El workflow lo resuelven `main` y 4ef69ba. **Aquí:** la clave solo viaja a `opendata.aemet.es` por HTTPS y una redirección a otro servidor no la hereda |
| R5 | Variantes A y B iguales al bruto con relieve UNKNOWN | En `f3_prevision10d` lo resuelve #157. En F3-C la nieve sin factor de relieve sigue siendo bruta (×1), pero ahora se declara por día en `nieve_horas_miembro_muestra_sin_factor_relieve` |
| R6 | `relleno_determinista` con HR = 0 rompía (`min(None, None)`) | **Corregido después:** sin Tw, la Tw mínima del día es UNKNOWN (`tw_min_parcial`, `horas_sin_tw`), y la nieve también si esa hora tenía precipitación |
| R9 | km de AROME sin el criterio de extremos ni el túnel | **Corregido después:** `km_arome` usa el criterio de `resumen_km` (también el de dato parcial) y publica los km por el túnel |
| R10 | Viento ausente en `viento_diario` | Lo resuelve `main` |

Las pruebas están en `tests/test_depuracion_fusion.py`. Las de R2 y R3 se comprobaron contra el código de `main`:
allí fallan.

## 3. Capacidad nueva: NWP-EVO

`scripts/nwp_evolucion.py`, documentado en [`NWP-EVOLUCION.md`](NWP-EVOLUCION.md). Analiza la evolución de las
predicciones entre pasadas:

| Aspecto | Qué hace |
|---|---|
| Multinivel | Niveles de presión, isocero, columna helada, capa cálida y gradiente 850–500 hPa |
| Multivariable | Todas las variables de la captura |
| Vectorial | Viento como (u, v) |
| Multidimensional | Pasada × plazo × nivel × variable × punto × miembro × modelo |
| Métricas | Deriva, vaivén, convergencia y acuerdo multimodelo |
| Martingala | Contraste prudente de si las revisiones son predecibles |

**Revisión independiente** (perfil `specialized-model-qa`):
- encontró que el primer diagnóstico de martingala daba hasta un 61 % de falsos positivos, y se corrigió;
- después, las pruebas detectan 16 de las 17 mutaciones del código y la que faltaba se cubrió.

**Límite principal:** no hay datos reales, porque la captura NWP-05 (B2) sigue sin activar.

## 4. Verificación

- **Local**, sobre la rama con `main` fusionado:
  - `ruff`, `compileall` e `integrity --check`;
  - `METEO_REQUIRE_BROWSER=1 python src/nowcast.py selftest`;
  - las 7 suites Node y `build.py`;
  - las pruebas nuevas, también con Python 3.10.
- **CI de GitHub:** el de la versión anterior del PR falló por `fromisoformat("…Z")` en Python 3.10. Se corrigió en
  d136568 y salió en verde.

## 5. Decisiones del titular

1. Fusionar el PR #156.
2. Revisar el PR #157, que recupera 0a457b3.
3. Borrar o archivar las ramas ya contenidas en `main`. Ninguna se ha borrado.
4. Activar NWP-05 (B2) para que NWP-EVO tenga datos.
5. Decidir si se tratan R5, R6, R9 y R10.
