# Paquete de evidencias · VI-D4 · Física de la nieve: producción y conservación

**PR:** #128
**Estado:** PREPARADO — sin ejecutar. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Revisar f(Tw) y temperatura del agua, eficiencia η, densidades, y el modelo de conservación (grado-día, radiación, lluvia, sublimación, redistribución, compactación). Hueco: no hay perfil de física de la nieve en el toolkit.

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `specialized-model-qa` | `specialized/specialized-model-qa.md` | `effef0d607e8955f` |
| `academic-statistician` | `academic/academic-statistician.md` | `4b023595c59becec` |
| `testing-reality-checker` | `testing/testing-reality-checker.md` | `6d32fcdb114233e1` |

Arranque de cada especialista: «Lee primero tu perfil `/tmp/ante/<ruta>` y adopta su método y formato de salida». Reglas comunes:

- Solo lectura: no editar código, no fusionar, no publicar, no tocar credenciales ni pesos.
- Cada hallazgo: ID, severidad P0/P1/P2, evidencia (fichero:línea, medida o captura), recomendación y esfuerzo S/M/L.
- Marcar cada afirmación como OBSERVADO, SUPUESTO o UNKNOWN. Prohibido inventar datos, cifras o citas.
- Un dato ausente no es cero; un perfil escrito no es una capacidad medida.

## Evidencias (SHA-256 al generar el paquete)

| Fichero | SHA-256 |
|---|---|
| `scripts/geo05_simulador.py:conservacion` | `ff27b51ac5c4e9de…` |
| `tests/test_geo05_simulador.py` | `62e3c79974cd43a7…` |
| `docs/SNOWMAKING-INTELLIGENCE.md` | `c9b13404261d70e5…` |

## Reproducción

```bash
python -m unittest tests.test_geo05_simulador -v
```

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | hecha |
| Pruebas sintéticas | 6 pruebas |
| Observaciones reales (retrospectivo) | ninguna |
| Habilidad predictiva demostrada (prospectiva) | ninguna |

## Criterios de aceptación

- capacidad ≠ producción ≠ espesor esquiable
- fuera de horizonte = UNKNOWN

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-D4/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
