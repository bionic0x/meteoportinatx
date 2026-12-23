# CI · superseded PR regressions

19 December 2026: queue snapshot 50 workflow runs, 36 unified regressions, 17 unified PR runs with a head no longer current among open PRs. This is a conservative classification from GitHub REST metadata; not all obsolete runs are necessarily safe to cancel outside the pure regression workflow.

ES: agrupar exclusivamente la regresión general por número de PR, cancelar revisiones sustituidas del mismo PR; preservar ejecuciones de main y manuales por run_id. No modificar la matriz Python 3.10/3.11/macOS, análisis estático, integridad, pruebas de navegador ni build. No tocar las colas de preservación, adquisición o publicación, ni cancelar manualmente trabajos existentes. Requiere CI del nuevo HEAD; la reducción real de cola debe medirse después de integrar.

EN: scope cancellation to superseded revisions of the same PR in the pure unified regression workflow. Main and manual runs have unique groups; no change to regression contents, archival writes or acquisitions. No retrospective cancellations. Measure actual impact after integration.

## 23-12-2026 · macOS en su propio workflow / macOS in its own workflow

ES: `macos-portability` pasa de `ci.yml` a `macos-portability.yml`, con los mismos pasos y disparadores. Motivo medido: de las 30 últimas ejecuciones no verdes de la regresión, 17 tenían Python 3.10 y 3.11 en verde y solo macOS cancelado, por falta de máquinas de GitHub en los casos revisados. La regresión unificada depende ahora solo de Linux. Un macOS cancelado no es un macOS superado: sigue visible en el commit, y la comprobación previa a publicar una versión exige su éxito en el SHA exacto. Si se cancela por falta de máquina, se relanza.

EN: same steps and triggers, separate workflow. A cancelled macOS run is not a pass; it stays visible on the commit, and release preflight requires its success on the exact SHA.
