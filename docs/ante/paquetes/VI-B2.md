# Paquete de evidencias · VI-B2 · NWP-05 captura prospectiva

**PR:** #113
**Estado:** PREPARADO — sin ejecutar. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Comprobar que la captura es reproducible, sin duplicados, sin reconstrucción retrospectiva y con pistas separadas.

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `engineering-data-engineer` | `engineering/engineering-data-engineer.md` | `3f6f629f0e4e00a0` |
| `specialized-model-qa` | `specialized/specialized-model-qa.md` | `effef0d607e8955f` |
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
| `scripts/nwp_capture.py` | `8f55d637a331a420…` |
| `docs/NWP-CAPTURA.md §4` | `ad11e82eb0daa822…` |
| una captura real verificada | (no es un fichero: evidencia a aportar) |

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | no declarado en el registro |
| Pruebas sintéticas | no declarado en el registro |
| Observaciones reales (retrospectivo) | no declarado en el registro |
| Habilidad predictiva demostrada (prospectiva) | no declarado en el registro |

## Criterios de aceptación

- verify íntegro en 7 días seguidos
- 0 conflictos no explicados
- tamaño ≤ 30 MB/día

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-B2/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
