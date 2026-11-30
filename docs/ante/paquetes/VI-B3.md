# Paquete de evidencias · VI-B3 · NWP-06 metadatos

**PR:** #114
**Estado:** PREPARADO — sin ejecutar. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Desafiar la inferencia del ciclo de ICON-EU-EPS y confirmar que nada inferido se usa como verificado.

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `meteo-convective-nowcasting-analyst` | `gis/meteo-convective-nowcasting-analyst.md` | `945d268893d2a24f` |
| `specialized-model-qa` | `specialized/specialized-model-qa.md` | `effef0d607e8955f` |
| `strategic-red-team` | `specialized/strategic-red-team.md` | `b01a3b0c0a958245` |
| `specialized-strategic-assurance-lead` | `specialized/specialized-strategic-assurance-lead.md` | `c13d8e16b60c0bfa` |

Arranque de cada especialista: «Lee primero tu perfil `/tmp/ante/<ruta>` y adopta su método y formato de salida». Reglas comunes:

- Solo lectura: no editar código, no fusionar, no publicar, no tocar credenciales ni pesos.
- Cada hallazgo: ID, severidad P0/P1/P2, evidencia (fichero:línea, medida o captura), recomendación y esfuerzo S/M/L.
- Marcar cada afirmación como OBSERVADO, SUPUESTO o UNKNOWN. Prohibido inventar datos, cifras o citas.
- Un dato ausente no es cero; un perfil escrito no es una capacidad medida.

## Evidencias (SHA-256 al generar el paquete)

| Fichero | SHA-256 |
|---|---|
| `docs/NWP-METADATOS.md` | `1d239cd6635dac9d…` |
| `src/pirineo_meta.py:model_metadata` | `4e6fd9d35d2876f3…` |
| `tests/test_pirineo_meta.py` | `dafb9614f0463213…` |

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | no declarado en el registro |
| Pruebas sintéticas | no declarado en el registro |
| Observaciones reales (retrospectivo) | no declarado en el registro |
| Habilidad predictiva demostrada (prospectiva) | no declarado en el registro |

## Criterios de aceptación

- inferido ≠ OK en todo el código
- pesos operacionales idénticos (prueba byte a byte)

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-B3/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
