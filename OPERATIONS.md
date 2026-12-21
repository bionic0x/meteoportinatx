# MeteoPortinatx · Evidencia operativa y hoja de ruta

**Español** · [English](OPERATIONS.en.md) · [README](README.md) · [Ciencia](SCIENCE.md)

El [STATUS.md generado](STATUS.md) es la vista de referencia de *metadatos*, no una comprobación en vivo. Se genera desde `RELEASE_STATUS.json` mediante `scripts/generate_status.py`; no se edita manualmente. Este documento complementario conserva evidencias operativas fechadas y puertas de aceptación, sin alterar metadatos de release ni afirmar disponibilidad actual.

## Estado operativo · 20 de diciembre de 2026

| Capa | Última evidencia de referencia y límites |
|---|---|
| Código | [#651](https://github.com/bionic0x/meteoportinatx/pull/651) fusionado en main: candidato 0.7.2; v0.7.2 aún sin tag comprobable. Corte documental [6230848](https://github.com/bionic0x/meteoportinatx/commit/6230848f480345713904ad9a6b500c0f86aa9e00), incorpora #669; [CI 50645127489](https://github.com/bionic0x/meteoportinatx/actions/runs/50645127489) en cola al verificar. |
| Pages / Render Free | [#500](https://github.com/bionic0x/meteoportinatx/issues/500) registra paridad exacta del 19/12 para [79c9c648](https://github.com/bionic0x/meteoportinatx/commit/79c9c648741cce05a58d11668847d7a78a7401d3): [Pages 50532162842](https://github.com/bionic0x/meteoportinatx/actions/runs/50532162842) y [sonda 50533748005](https://github.com/bionic0x/meteoportinatx/actions/runs/50533748005), 1.735 registros SHA-256, API/CORS y ambos dominios FRESH en ese corte. No extrapolar a main actual; Render Free es efímero, sin SLA. |
| Continuidad | #500 documenta 8/10 capturas consecutivas CLOUD-03 y restauración independiente 12/12 originales; `archive.yml` y la restauración semanal siguen sin acreditar el criterio #257. No confundir archivos distintos. |
| Ciencia | #500 registra 136 pares MF MATCHED_EXPERIMENTAL de 12.477 ventanas, cero registros del ledger oficial; H10.6 tiene control sintético y restauración, no validación instrumental. |
| Fuentes sensibles | PORTUS continúa en cuarentena; LI/FCI/VIIRS en piloto. UNKNOWN ante falta de datos o permisos. |
| Seguridad | [#259](https://github.com/bionic0x/meteoportinatx/issues/259) abierto; [#636](https://github.com/bionic0x/meteoportinatx/pull/636) integrado para aislar adquisición AEMET con secretos. CI y manifiestos no sustituyen auditoría de seguridad ni validación científica. |

No se ha certificado de nuevo el despliegue en esta revisión documental. Los cortes de código, publicación, restauración y observaciones son independientes. [Actions](https://github.com/bionic0x/meteoportinatx/actions) · [Issues](https://github.com/bionic0x/meteoportinatx/issues).

<details>
<summary>Referencia operativa anterior (19 de diciembre; histórica, no actual)</summary>

## Estado operativo · 19 de diciembre de 2026

| Capa | Estado y evidencia |
|---|---|
| Código | Evidencia anterior al candidato 0.7.2; consultar estado actualizado arriba. |
| GitHub Pages | Publicación por snapshots, [50515809596](https://github.com/bionic0x/meteoportinatx/actions/runs/50515809596) completada el 19/12. Publicación de #319 [50518228573](https://github.com/bionic0x/meteoportinatx/actions/runs/50518228573) pendiente al corte. No se garantiza cadencia de seis horas ni vigilancia permanente. |
| Render Free | LIVE en [3aa1717](https://github.com/bionic0x/meteoportinatx/commit/3aa1717cefc47eb6ffd7865dd72b3d6542001ef8), #450; [paridad 50512846552](https://github.com/bionic0x/meteoportinatx/actions/runs/50512846552) PASS para ese commit. Main ha avanzado posteriormente. |
| Resiliencia | #318 limita caché y #317 retención; worker de metadatos reducido a uno. #436/#442 reutilizan generaciones Pages íntegras y vigentes sin repetir adquisición; #444/#450 mejoran arranque y admiten parcial explícito sin reemplazar una generación válida por otra incompleta. Plan Free, almacenamiento efímero, autodespliegue desactivado; no SLA. |
| NWP-05/EVO y A1 | Capturas reales, comparación entre ciclos OK, ledger y métricas experimentales. Cron de archivo privado A1 definido; serie recurrente completa, restauración independiente del ledger y calibración oficial aún no acreditadas. |
| Archivo privado | RC3 bootstrap/refresco, H10 restauración de originales, 27 ZIP regionales y replay RC4 de 92 registros con readback. Las 18 semillas ALP se restauran desde Release de archivo; son distintas del almacén privado. No garantía de archivo recurrente de todos los dominios. |
| RC4/H10 | Contratos y replays científicos integrados; cero score prospectivo certificado en la captura RC4 del 19/12. H10 conserva balances y sensibilidad, no validación observacional. |
| PORTUS / rayos | PORTUS suspendido cautelarmente; canales afectados UNKNOWN. La disponibilidad de MTG-LI y otras fuentes depende de credenciales, permisos y frescura. No se garantiza cobertura pública de rayos. |
| Calidad e integridad | CI específica y unificada de #467/#468 superadas; #471 tiene CI nueva pendiente después de corregir unidades ecCodes. SHA-256 generado en publicación (#286); no sustituye pentest, validación científica ni paridad HTTP. |

Corte revisado de código: [c2f514e](https://github.com/bionic0x/meteoportinatx/commit/c2f514e9e238288e667293a07b03e9b2e6a4e1fd), incluye #319, #469 y #474. Mediciones separadas por ejecución, no certificación de toda la rama desplegada. [Actions](https://github.com/bionic0x/meteoportinatx/actions) · [Issues](https://github.com/bionic0x/meteoportinatx/issues).

</details>


## Corte adicional de código · 20 de diciembre de 2026

En [21527d8](https://github.com/bionic0x/meteoportinatx/commit/21527d8f4ef98b055e0a03e600ddd9c789dfe139), MTG-LI [#652](https://github.com/bionic0x/meteoportinatx/pull/652) está fusionado en main; FCI [#654](https://github.com/bionic0x/meteoportinatx/pull/654) sigue abierto al corte. CI [50645647552](https://github.com/bionic0x/meteoportinatx/actions/runs/50645647552) y Pages [50645647574](https://github.com/bionic0x/meteoportinatx/actions/runs/50645647574) no habían finalizado al revisar. No se transfiere paridad histórica. El [tag v0.7.1](https://github.com/bionic0x/meteoportinatx/releases/tag/v0.7.1) era el último comprobado al corte; no se encontró el tag v0.7.2. La [rama experimental](https://github.com/bionic0x/meteoportinatx/tree/release/0.8.0-dev) permanece separada. Sin promoción operativa ni predictiva.

## Reconciliación de publicación · 21 de diciembre de 2026

La [release v0.7.2 de GitHub](https://github.com/bionic0x/meteoportinatx/releases/tag/v0.7.2) (ID 490503462, publicada el 20/12 a las 23:26:54 UTC) apunta a [ad1fc10](https://github.com/bionic0x/meteoportinatx/commit/ad1fc1009f1561ef16279a3200d123de96227e20). [CI exacta 50694502735](https://github.com/bionic0x/meteoportinatx/actions/runs/50694502735) PASS. [Pages 50694502731](https://github.com/bionic0x/meteoportinatx/actions/runs/50694502731) estaba en ejecución al consultar. La API de Render informó del despliegue dep-dck6bnrtqb8s7380n37g live para el mismo SHA etiquetado, finalizado a las 23:34:26 UTC. Son metadatos de despliegue, no una sonda independiente de orígenes públicos ni una medición de frescura. No se acredita aceptación exacta de tres recibos. La puerta de prepublicación exige ausencia de tag y no debe reutilizarse como aceptación posterior. Conservar el tag inmutable y auditar independientemente el SHA publicado. Continúan abiertas las puertas operativa, científica y de restauración recurrente.

La automatización documental [#678](https://github.com/bionic0x/meteoportinatx/pull/678) se fusionó en [5ac4dab](https://github.com/bionic0x/meteoportinatx/commit/5ac4dab731776eaa251516f468f11a23010d0c15), después de la release etiquetada. Su CI/Pages se separa de la evidencia del tag. NEXUS [#658](https://github.com/bionic0x/meteoportinatx/pull/658) sigue como borrador separado, ahora con base main.

## Matriz de madurez

El [catálogo científico y matriz de madurez generados](docs/CATALOG.md) separan fase, tipos de evidencia y siguiente puerta de aceptación. El catálogo es un corte editorial fechado, no una comprobación en vivo ni promoción científica automática.

## Prioridades y puertas de aceptación

| Prioridad | Próxima puerta |
|---|---|
| P0 · 0.7.2 | Aceptación independiente del SHA etiquetado, posterior a publicación, según [#500](https://github.com/bionic0x/meteoportinatx/issues/500); no confundir release de software con GO operativo. |
| P0 · Continuidad | Restaurar AROME desde Drive en runner limpio (#663); completar recurrencia y restore del archivo correspondiente (#257), comprobar Pages/Render y manifiesto de la revisión candidata. |
| P0 · RC4 / H10.6 | Recuperar observaciones maduras con QC y testigo temporal independiente; comparar M0–M3 y H9/H10 sobre soporte común; resolver presión y cobertura vertical (#399, #261, #480). |
| P0 · Seguridad | Conservar protecciones, permisos mínimos, originales y recibos fallidos; completar auditoría #259. |
| P1 · 0.7.3 | Reconciliar NEXUS tras publicar 0.7.2 (#658), con CI exacta y sin cambios implícitos de pesos. |
| P1 · 0.8.0 | #501: soporte espacial, validación independiente y restauración recurrente; H11/WFJ: convergencia temporal/espacial, hidráulica SSA/LWC, temperatura superficial, albedo, SWE y drenaje. |
| P1 · Satélite y mar | Validar adquisición autorizada LI/FCI/VIIRS y productos marinos, procedencia, cobertura, unidades, latencia, archivo y recuperación; replay DANA sin reconstruir pronósticos prospectivos a posteriori. |

El archivo NWP público conserva respuestas y derivados sin sobrescribir; no es almacén privado. El puente opcional `METEO_BACKEND_URL` requiere snapshots coherentes como respaldo. No se garantiza vigilancia permanente ni entrega de alertas.
