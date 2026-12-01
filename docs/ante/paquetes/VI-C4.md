# Paquete de evidencias · VI-C4 · Laboratorio v0.7 ASI y Snowmaking Intelligence

**PR:** #121
**Estado:** PREPARADO — sin ejecutar. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Evaluar comprensión, accesibilidad (WCAG 2.2 AA, daltonismo, reducción de movimiento) y la honestidad de los mensajes (no probabilidad, no aviso).

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `design-ux-architect` | `design/design-ux-architect.md` | `7d373da3fd204db3` |
| `design-ui-designer` | `design/design-ui-designer.md` | `4dc51255ffcb47e2` |
| `testing-accessibility-auditor` | `testing/testing-accessibility-auditor.md` | `362935907af23839` |
| `design-inclusive-visuals-specialist` | `design/design-inclusive-visuals-specialist.md` | `6529724ca198344f` |
| `design-ui-finish-gate-reviewer` | `design/design-ui-finish-gate-reviewer.md` | `cc2cc803782a7917` |
| `testing-evidence-collector` | `testing/testing-evidence-collector.md` | `ff1868ae89f3be62` |
| `specialized-strategic-assurance-lead` | `specialized/specialized-strategic-assurance-lead.md` | `c13d8e16b60c0bfa` |

Arranque de cada especialista: «Lee primero tu perfil `/tmp/ante/<ruta>` y adopta su método y formato de salida». Reglas comunes:

- Solo lectura: no editar código, no fusionar, no publicar, no tocar credenciales ni pesos.
- Cada hallazgo: ID, severidad P0/P1/P2, evidencia (fichero:línea, medida o captura), recomendación y esfuerzo S/M/L.
- Marcar cada afirmación como OBSERVADO, SUPUESTO o UNKNOWN. Prohibido inventar datos, cifras o citas.
- Un dato ausente no es cero; un perfil escrito no es una capacidad medida.

## Evidencias (SHA-256 al generar el paquete)

| Fichero | SHA-256 |
|---|---|
| `lab/v07/index.html` | `acc55dfaa3e2a522…` |
| `lab/v07/asi.js` | `8e751b12c9cc7e61…` |
| `docs/V07-DISENO.md` | `9618b4a4c7865605…` |
| `docs/SNOWMAKING-INTELLIGENCE.md` | `b0b327c7691ffd54…` |

## Reproducción

```bash
cd lab/v07 && python3 -m http.server 8000  # abrir http://localhost:8000
```

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | prototipo de laboratorio |
| Pruebas sintéticas | renderizado con datos sintéticos y reales |
| Observaciones reales (retrospectivo) | no aplica |
| Habilidad predictiva demostrada (prospectiva) | ninguna (las ventanas no están verificadas) |

## Criterios de aceptación

- WCAG 2.2 AA
- sin estados en inglés
- decisión del titular antes de publicar

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-C4/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
