# MeteoPortinatx · STATUS

> Vista generada desde `RELEASE_STATUS.json`. No es una comprobación en vivo. Los cortes de evidencia no cambian por regenerar este archivo.

## Código y release

| Campo | Valor |
|---|---|
| Versión de trabajo | `0.7.4-dev` |
| Última release declarada | `0.7.3` |
| Última release publicada según metadatos | `0.7.3` |
| Tag publicado | `v0.7.3` |
| Commit etiquetado | `a035928c827ead8f91293259d62fc99819d96068` |
| Publicado (UTC) | `2026-12-21T10:30:40Z` |
| Aceptación exacta independiente | PASS (corte histórico) |
| Preparación operativa | NO GO / no acreditada |
| Validación científica | No acreditada |
| Disco forense duradero | No acreditado |

## Componentes

| Componente | Versión de código |
|---|---|
| pirineo_core | `0.7.4-dev` |
| pirineo_extended | `0.7.4-dev` |
| portinatx_core | `0.7.4-dev` |
| public_api | `0.7.4-dev` |
| regional_engine | `0.7.4-dev` |
| unified_application | `0.7.4-dev` |

## Últimas mediciones registradas (históricas)

Corte de metadatos: `2026-12-19T17:22:42Z`. No implica frescura, paridad ni disponibilidad actuales.

| Origen | Commit observado | Estado registrado |
|---|---|
| pages | `a78fc922a7e97dfa4947254260017523edc813ff` | success |
| render | `3aa1717cefc47eb6ffd7865dd72b3d6542001ef8` | live, version and backend commit parity passed. Independent Pirineo probe verified 5 parts per origin and 8 models per origin at 16:46:41Z. |

## Criterios de promoción

Consultar [criterios 0.7.0](docs/ACEPTACION-0.7.0.md) y [gate #500](https://github.com/bionic0x/meteoportinatx/issues/500). La versión de trabajo no declara una release ni acredita habilidad predictiva.

Regenerar: `python scripts/generate_status.py --write`. Verificar: `python scripts/generate_status.py --check`.
