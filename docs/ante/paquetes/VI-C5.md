# Paquete de evidencias · VI-C5 · Investigación GEO-01b/03/05, innivación y accesos

**PR:** #122
**Estado:** PREPARADO — sin ejecutar. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Desafiar los descriptores de cubeta y los protocolos antes de congelarlos; revisar licencias y solicitudes.

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `academic-geographer` | `academic/academic-geographer.md` | `4acf4a6ee6ae96ce` |
| `academic-statistician` | `academic/academic-statistician.md` | `4b023595c59becec` |
| `gis-spatial-data-scientist` | `gis/gis-spatial-data-scientist.md` | `03254a9fa2a95228` |
| `strategic-red-team` | `specialized/strategic-red-team.md` | `b01a3b0c0a958245` |
| `support-legal-compliance-checker` | `support/support-legal-compliance-checker.md` | `08d938c5666e41b3` |
| `specialized-strategic-assurance-lead` | `specialized/specialized-strategic-assurance-lead.md` | `c13d8e16b60c0bfa` |

Arranque de cada especialista: «Lee primero tu perfil `/tmp/ante/<ruta>` y adopta su método y formato de salida». Reglas comunes:

- Solo lectura: no editar código, no fusionar, no publicar, no tocar credenciales ni pesos.
- Cada hallazgo: ID, severidad P0/P1/P2, evidencia (fichero:línea, medida o captura), recomendación y esfuerzo S/M/L.
- Marcar cada afirmación como OBSERVADO, SUPUESTO o UNKNOWN. Prohibido inventar datos, cifras o citas.
- Un dato ausente no es cero; un perfil escrito no es una capacidad medida.

## Evidencias (SHA-256 al generar el paquete)

| Fichero | SHA-256 |
|---|---|
| `scripts/geo01b_cubetas.py` | `36de486e267ed1e6…` |
| `tests/test_geo01b_cubetas.py` | `d6880fb5c2efc8d5…` |
| `docs/SEPI-GEO-01b.md` | `5abedfcf3375794c…` |
| `docs/SEPI-GEO-03.md` | `1dbb473d28949b62…` |
| `docs/SEPI-GEO-05.md` | `a5569ddd7b55aaef…` |
| `docs/INNIVACION-INVENTARIO.md` | `b5eaf48bf7b8e2f0…` |
| `docs/SOLICITUDES-ACCESO.md` | `7cd5e23170941adb…` |

## Reproducción

```bash
python -m unittest tests.test_geo01b_cubetas -v
```

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | descriptores hechos; protocolos en borrador |
| Pruebas sintéticas | 5 pruebas |
| Observaciones reales (retrospectivo) | ninguna todavía |
| Habilidad predictiva demostrada (prospectiva) | no aplica |

## Criterios de aceptación

- ningún protocolo se congela sin revisión
- el inventario cita fuente y fecha de cada cifra

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-C5/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
