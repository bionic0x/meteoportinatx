# Paquete de evidencias · VI-B1 · CLOUD-03 archivado en Drive

**PR:** #112
**Estado:** PREPARADO — sin ejecutar. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Revisar el flujo simulacion/prueba/real, la cadena de manifiestos en disco vacío, el manejo de secretos y las alertas.

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `engineering-devops-automator` | `engineering/engineering-devops-automator.md` | `1b67b3bdc6a076d4` |
| `engineering-code-reviewer` | `engineering/engineering-code-reviewer.md` | `7509fcc3ea1dda46` |
| `testing-reality-checker` | `testing/testing-reality-checker.md` | `6d32fcdb114233e1` |
| `specialized-strategic-assurance-lead` | `specialized/specialized-strategic-assurance-lead.md` | `c13d8e16b60c0bfa` |

Arranque de cada especialista: «Lee primero tu perfil `/tmp/ante/<ruta>` y adopta su método y formato de salida». Reglas comunes:

- Solo lectura: no editar código, no fusionar, no publicar, no tocar credenciales ni pesos.
- Cada hallazgo: ID, severidad P0/P1/P2, evidencia (fichero:línea, medida o captura), recomendación y esfuerzo S/M/L.
- Marcar cada afirmación como OBSERVADO, SUPUESTO o UNKNOWN. Prohibido inventar datos, cifras o citas.
- Un dato ausente no es cero; un perfil escrito no es una capacidad medida.

## Evidencias (SHA-256 al generar el paquete)

| Fichero | SHA-256 |
|---|---|
| `.github/workflows/archive-gdrive.yml` | `faf63aee5cfd7ccb…` |
| `scripts/archive_store.py` | `c2d80928b43bcc4a…` |
| `tests/test_archive_store.py` | `a0682b83d84e657c…` |
| ejecución en modo simulacion | (no es un fichero: evidencia a aportar) |

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | no declarado en el registro |
| Pruebas sintéticas | no declarado en el registro |
| Observaciones reales (retrospectivo) | no declarado en el registro |
| Habilidad predictiva demostrada (prospectiva) | no declarado en el registro |

## Criterios de aceptación

- simulación verde en Actions
- ningún secreto en logs
- prueba real con restaurado_identico=true
- GDRIVE_ARCHIVE solo tras la prueba

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-B1/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
