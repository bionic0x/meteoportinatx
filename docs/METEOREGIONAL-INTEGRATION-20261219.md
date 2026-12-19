# METEOREGIONAL · Integration and evidence contract / Contrato de integración y evidencia

**ES | [EN](#english)** · 19 diciembre 2026 · PR #319 · revisión auditada `07d3113984c7898b7b956994c1fce1e6018db081`

## Español

### Alcance y estado
METEOREGIONAL es un laboratorio de diagnóstico, no un producto operacional calibrado. Las capturas meteorológicas, los ensayos físicos y sus artefactos se mantienen separados del producto público. No deben sustituir las salidas ALP/H10 de main, ni convertirse en decisiones sobre pistas, remontes o cañones reales. No se asigna un número de versión de producción por esta integración.

La rama experimental incorpora una malla regional, ensembles separados por familia, interpolación termodinámica vertical, contraste de fase, SLR, radiación topográfica, manto H9 y sensibilidad de innivación GEO-05. Las ventanas por activo no constituyen una orden de producción; las capacidades de red, áreas, caudales y rendimientos de Masella son escenarios no certificados.

### Evidencia reproducible

| Experimento | Run | Resultado técnico |
|---|---:|---|
| Agregación diaria corregida | 50496811327 | 3600 comparaciones sin discrepancias; 24 recibos deterministas y 36 ensemble |
| Replay histórico | 50512958276 | 24 recibos verificados; schema 1 reproducido sin reescritura |
| Congelación prospectiva | 50495417684 | 1340 registros, ciclo no certificado, sin pares observacionales maduros |
| Registro SMA | 50499983347 | 6 candidatos de evaluación ICON-EU, 2 estaciones, 3 ventanas; admisión pendiente |
| Adquisición individual Masella | 50511200215 | ICON-EU: 51 bloqueados por dos series para un nodo; AROME: 36 válidos |
| Forense ICON-EU | 50511768882 | 12 recibos verificados; diferencias físicas dentro de la ventana objetivo |
| Nueva adquisición por nodo | 50512439854 | 51 ICON-EU, 36 AROME y 36 comunes; seis nodos |
| Manto combinado | 50512710684 | 648 trayectorias teóricas; residual horario máximo 7.11e-15 mm; 47/39 h completas |
| Preservación privada | 50510865336 | 18 ZIP originales con readback Drive verificado, incluido el prospectivo |

Cada replay debe identificar manifiestos, archivos SHA-256, versión del algoritmo, periodo UTC y unidades. El schema 1 reproduce exclusivamente las agregaciones antiguas; schema 2 asigna precipitación y rachas al intervalo precedente (inicio, fin] y variables instantáneas al [inicio, fin). No se cambia un archivo histórico para adaptarlo al nuevo cálculo.

Una respuesta por nodo reduce incoherencias entre lotes, no acredita el ciclo meteorológico. Los conflictos históricos se conservan; no se readmiten por mayoría. Las familias no se mezclan ni se presentan como miembros independientes de un único ensemble.

### Integración y guardarraíles

- Conservar el branch-only push de investigación; ningún cron nuevo ni publicación automática de artefactos.
- Mantener la preservación privada en main con su control de repositorio, rama, evento y cuota, sin secretos en PR.
- Los workflows históricos con run ID fijo son replays de un episodio concreto, no servicios recurrentes. Su reproducción tras caducidad exige originales restaurados y verificados; no se recaptura un pronóstico antiguo.
- La columna Checkout token de la tabla indica si el checkout evita expresamente persistir credenciales. Normalizar los casos Default en una revisión controlada, sin desencadenar capturas innecesarias.
- Mantener los módulos de laboratorio fuera de build, publicación y alertas hasta una decisión de promoción explícita. Los campos UNKNOWN permanecen UNKNOWN.
- No declarar habilidad predictiva hasta completar pares prospectivos con QC, representatividad espacial y temporal y métricas propias por familia.
- Separar H9 experimental de H10 operativo/experimental existente. No sustituir el balance energético H10 por el bucket H9.

### Puerta de aceptación

1. Regresión unificada verde para el merge candidato actual (Python 3.10/3.11 y macOS), no solo selftests.
2. Identidad de los archivos solapados y comprobación de dependencias contra main actualizado.
3. Inventario de replays, originales duraderos y procedimiento de restauración antes del vencimiento.
4. Prueba de aislamiento: los scripts regional_grid no alimentan la publicación o las decisiones operativas sin promoción explícita.
5. Contrato de validación SMA: método de medición, QC y representatividad documentados, verificación sin cambiar umbrales después de observar.
6. Etiquetado de incertidumbre y capacidades desconocidas. La fusión de código de laboratorio no certifica el modelo.
7. Actualizar documentación de release solo tras aceptación; no declarar METEOREGIONAL 0.4 publicada.

Estado en la revisión auditada: draft; regresión unificada en curso; 18 originales confirmados, no todos los artefactos más recientes; 0 pares observacionales admitidos en el plan SMA. Los replays históricos pueden ser técnicamente reproducibles sin ser científicamente validados.

## English

### Scope and status
METEOREGIONAL is a diagnostic research laboratory, not a calibrated operational forecast. The regional grids, separate model-family ensembles, vertical wet-bulb interpolation, precipitation phase, snow-to-liquid ratio, terrain radiation, H9 snowpack and GEO-05 snowmaking sensitivity studies do not replace the ALP/H10 production chain. No production release is implied by merging the laboratory.

The evidence table above records successful technical experiments. The historical schema 1 remains reproducible without rewriting archives; schema 2 assigns preceding-hour precipitation and gusts to (start, end] and instantaneous variables to [start, end). Every replay must retain source SHA-256 hashes, UTC validity, units and algorithm identity. A single native-node response reduces internal acquisition conflicts but does not attest initialization time. Conflicts are retained; no majority-based readmission or pooling across model families.

Masella calculations are hypothetical: asset locations originate from OSM, not a verified machine fleet, and hydraulic capacity, effective patch area and machine efficiency are scenario assumptions. H9's simple snow bucket does not supersede H10's energy-balance research. Missing forcing stops the trajectory; no extrapolation below model terrain or after coverage ends.

### Integration gates
Keep research branch push triggers restricted and do not introduce schedules or automatic publication. The existing private archive workflow remains on trusted main with repo/ref/event and quota guards. Fixed-run replays are historical event-specific experiments: restore and verify original files after GitHub retention expires, never recreate the original forecast by fetching current data. Checkout credentials should not persist in research jobs; the inventory identifies remaining defaults for controlled hardening.

Acceptance requires green unified CI on the actual merge candidate, dependency review against current main, durable restoration of all required original artifacts, publication/alert isolation, and observational admission with documented measurement method and QC. Technical success is not scientific validation. No promotion or release version is implied, and the 36 common Masella assets are not a validated operational fleet.

As of the audited revision, 18 original ZIPs are confirmed via Drive readback, including the prospective freeze. The SMA verification plan has zero admitted observations; further artifact preservation and calibration remain open.

## Workflow inventory / Inventario de workflows

This table is a snapshot of the 48 regional-grid workflow additions in the audited PR, not the entire repository. Fixed numeric run IDs are explicitly historical. The checkout token column refers to checkout credential persistence, not to the presence of a GitHub read token. Days refer to configured GitHub artifact retention, not Drive retention.

| Workflow | Role | Trigger | Fixed source run IDs | Retention (days) | Checkout token persistence |
|---|---|---|---|---:|---|
| `regional-grid-5d.yml` | Capture / diagnostic | Branch + manual | — | 14 | Default |
| `regional-grid-albedo.yml` | Replay | Branch + manual | 50491855240 | 14 | Default |
| `regional-grid-alternates.yml` | Replay | Branch + manual | 50481284708 | 14 | Default |
| `regional-grid-audit.yml` | Replay | Branch + manual | 50472376816 | 14 | Default |
| `regional-grid-deterministic-phase.yml` | Capture / diagnostic | Branch + manual | — | 14 | Default |
| `regional-grid-directional-sx.yml` | Capture / diagnostic | Branch + manual | — | 90 | No |
| `regional-grid-ensemble.yml` | Capture / diagnostic | Branch + manual | — | 14 | Default |
| `regional-grid-gefs-vertical.yml` | Capture / diagnostic | Branch + manual | — | 90 | No |
| `regional-grid-interval-replay.yml` | Replay | Branch + manual | 50472376816, 50473643489 | 14 | Default |
| `regional-grid-masella-artificial-pack.yml` | Replay | Branch + manual | 50510957197, 50511513143 | 90 | No |
| `regional-grid-masella-combined-pack.yml` | Replay | Branch + manual | 50511200215, 50512439854 | 90 | No |
| `regional-grid-masella-hydraulic.yml` | Replay | Branch + manual | 50510957197 | 90 | No |
| `regional-grid-masella-native.yml` | Capture / diagnostic | Branch + manual | — | 90 | No |
| `regional-grid-masella-per-asset.yml` | Capture / diagnostic | Branch + manual | — | 90 | No |
| `regional-grid-masella-unique-node.yml` | Replay | Branch + manual | 50511200215 | 90 | No |
| `regional-grid-mf-nivo-replay.yml` | Replay | Branch + manual | 50494751838 | 30 | Default |
| `regional-grid-mf-nivo.yml` | Capture / diagnostic | Branch + manual | — | 30 | Default |
| `regional-grid-mobile-snow.yml` | Replay | Branch + manual | 50492746959 | 14 | Default |
| `regional-grid-native-conflict.yml` | Replay | Branch + manual | 50511200215 | 90 | No |
| `regional-grid-phase-contrast.yml` | Replay | Branch + manual | 50484901977 | 14 | Default |
| `regional-grid-phase-replay.yml` | Replay | Branch + manual | 50484901977 | 14 | Default |
| `regional-grid-phase.yml` | Capture / diagnostic | Manual | — | 14 | Default |
| `regional-grid-prospective-freeze.yml` | Replay | Branch + manual | 50473643489, 50491855240, 50492341656 | 90 | Default |
| `regional-grid-prospective-preserve.yml` | Private archive | PR + manual | — | — | No |
| `regional-grid-residual.yml` | Capture / diagnostic | Branch + manual | — | 14 | Default |
| `regional-grid-shortwave.yml` | Capture / diagnostic | Branch + manual | — | 14 | Default |
| `regional-grid-slr.yml` | Capture / diagnostic | Branch + manual | — | 14 | Default |
| `regional-grid-sma-06utc.yml` | Replay | Branch + manual | 50495417684 | 90 | No |
| `regional-grid-sma-bulletin.yml` | Replay | Branch + manual | 50495825315 | 30 | Default |
| `regional-grid-sma-evaluator.yml` | Replay | Branch + manual | 50499983347, 50502947111 | 90 | No |
| `regional-grid-sma-instrument.yml` | Capture / diagnostic | Branch + manual | — | 90 | No |
| `regional-grid-sma-replay.yml` | Replay | Branch + manual | 50495825315 | 30 | Default |
| `regional-grid-sma-spatial.yml` | Replay | Branch + manual | 50497903654, 50495417684 | 90 | No |
| `regional-grid-sma-stations.yml` | Capture / diagnostic | Branch + manual | — | 90 | No |
| `regional-grid-sma-terrain.yml` | Replay | Branch + manual | 50497903654, 50495417684, 50497583891 | 90 | No |
| `regional-grid-sma-verification-plan.yml` | Replay | Branch + manual | 50498433224, 50497583891 | 90 | No |
| `regional-grid-sma.yml` | Capture / diagnostic | Branch + manual | — | 30 | Default |
| `regional-grid-snow-observations.yml` | Capture / diagnostic | Branch + manual | — | 30 | Default |
| `regional-grid-snowmaking-shelter.yml` | Replay | Branch + manual | 50504895851 | 90 | No |
| `regional-grid-snowmaking-thermal.yml` | Replay | Branch + manual | 50484901977, 50503948525 | 90 | No |
| `regional-grid-snowmaking-wind.yml` | Capture / diagnostic | Branch + manual | — | 90 | No |
| `regional-grid-snowpack.yml` | Replay | Branch + manual | 50484901977 | 14 | Default |
| `regional-grid-solar-replay.yml` | Replay | Branch + manual | 50491080172 | 14 | Default |
| `regional-grid-sx-angular.yml` | Replay | Branch + manual | 50505763745 | 90 | No |
| `regional-grid-terrain-snowpack.yml` | Capture / diagnostic | Branch + manual | — | 14 | Default |
| `regional-grid-terrain-solar.yml` | Capture / diagnostic | Manual | — | 14 | Default |
| `regional-grid-vertical-bracket.yml` | Replay | Branch + manual | 50484901977 | 90 | No |
| `regional-grid-wind.yml` | Capture / diagnostic | Branch + manual | — | 14 | Default |

## Evidence links / Enlaces

- [Unified integration](https://github.com/bionic0x/meteoportinatx/actions/runs/50515392563)
- [Historical replay](https://github.com/bionic0x/meteoportinatx/actions/runs/50512958276)
- [Drive readback of 18 originals](https://github.com/bionic0x/meteoportinatx/actions/runs/50510865336)
- [Prospective freeze](https://github.com/bionic0x/meteoportinatx/actions/runs/50495417684)
- [Masella combined replay](https://github.com/bionic0x/meteoportinatx/actions/runs/50512710684)

## Hardening amendment / Adenda de seguridad

All 48 regional-grid workflow checkouts now explicitly set `persist-credentials: false`; the private archive workflow is unchanged. For 45 experimental branch push filters, the workflow's own YAML path was removed to prevent configuration-only edits from triggering historical replays or fresh acquisition. Four former workflow-only push triggers are now manual-only; the remaining 41 retain their original script-path filters and branch restriction. No schedules, permissions, source-run pins or artifact retention policies were changed. The inventory above remains the original audited snapshot.

Los 48 workflows regionales pasan a checkout sin persistencia de credenciales. Se excluyen cambios exclusivamente YAML de los 45 disparadores de rama; cuatro quedan solo manuales y 41 conservan sus filtros de scripts. Sin cambios en permisos, secretos, originales fijados ni retención. La tabla anterior conserva la instantánea original de auditoría.
