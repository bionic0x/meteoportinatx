# Paquete de evidencias · VI-B4 · OBS-03 Davis y QC

**PR:** #115
**Estado:** PREPARADO — sin ejecutar. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Revisar umbrales B0–B3, puertas de permiso y credenciales, y la atribución.

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `academic-statistician` | `academic/academic-statistician.md` | `4b023595c59becec` |
| `engineering-data-engineer` | `engineering/engineering-data-engineer.md` | `3f6f629f0e4e00a0` |
| `support-legal-compliance-checker` | `support/support-legal-compliance-checker.md` | `08d938c5666e41b3` |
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
| `src/obs_qc.py` | `686a995e5cd07bd0…` |
| `src/obs_davis.py` | `9ae479f7f78a767d…` |
| `docs/OBS-SOLICITUDES.md` | `2b38a5e5a915a419…` |
| `docs/datos/obs-net/cynp-atribucion-20261130.png` | `8d5f121a9e5df8d4…` |

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | no declarado en el registro |
| Pruebas sintéticas | no declarado en el registro |
| Observaciones reales (retrospectivo) | no declarado en el registro |
| Habilidad predictiva demostrada (prospectiva) | no declarado en el registro |

## Criterios de aceptación

- sin petición sin permiso (prueba)
- B3 nunca usable sin revisión
- atribución visible

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-B4/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
