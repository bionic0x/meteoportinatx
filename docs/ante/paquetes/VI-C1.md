# Paquete de evidencias · VI-C1 · Procedimiento único de Drive y caducidad de claves

**PR:** #118
**Estado:** PREPARADO — sin ejecutar. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Revisar que ningún secreto sale por argumentos, registros ni ficheros con permisos laxos, y que nada se activa sin la prueba real.

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `security-secrets-credential-engineer` | `security/security-secrets-credential-engineer.md` | `54be8aed059f97d2` |
| `engineering-devops-automator` | `engineering/engineering-devops-automator.md` | `1b67b3bdc6a076d4` |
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
| `scripts/drive_setup.py` | `475c487b2b642d5b…` |
| `tests/test_drive_setup.py` | `de9e6780caad1fde…` |
| `scripts/check_credential_expiry.py` | `4079c65ebff5b827…` |
| `tests/test_credential_expiry.py` | `fd5c8741ea73d20a…` |
| `docs/DATA-PERSIST.md` | `52181e9441dbb863…` |

## Reproducción

```bash
python -m unittest tests.test_drive_setup tests.test_credential_expiry -v
```

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | hecha |
| Pruebas sintéticas | 5 + 2 pruebas |
| Observaciones reales (retrospectivo) | no aplica (sin credenciales) |
| Habilidad predictiva demostrada (prospectiva) | no aplica |

## Criterios de aceptación

- secretos solo por stdin
- GDRIVE_ARCHIVE solo tras la prueba en GitHub
- JWT: solo se lee exp

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-C1/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
