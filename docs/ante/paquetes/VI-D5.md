# Paquete de evidencias · VI-D5 · Forense y procedencia (23-nov a 1-dic)

**PR:** —
**Estado:** EJECUTADO 2026-12-02 · ACEPTA CON RESERVAS (0 P0, 4 P1) · informe docs/ante/informes/fase-d/VI-D5.md. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Verificar que el pronóstico congelado (Previous Runs D-1/D-3), la reconstrucción retrospectiva y la XEMA están separados; que ninguna evidencia operativa o testimonial se ha inventado; y desafiar la conclusión sobre la inversión del 28–29-nov.

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `testing-evidence-collector` | `testing/testing-evidence-collector.md` | `ff1868ae89f3be62` |
| `strategic-red-team` | `specialized/strategic-red-team.md` | `b01a3b0c0a958245` |
| `testing-reality-checker` | `testing/testing-reality-checker.md` | `6d32fcdb114233e1` |

Arranque de cada especialista: «Lee primero tu perfil `/tmp/ante/<ruta>` y adopta su método y formato de salida». Reglas comunes:

- Solo lectura: no editar código, no fusionar, no publicar, no tocar credenciales ni pesos.
- Cada hallazgo: ID, severidad P0/P1/P2, evidencia (fichero:línea, medida o captura), recomendación y esfuerzo S/M/L.
- Marcar cada afirmación como OBSERVADO, SUPUESTO o UNKNOWN. Prohibido inventar datos, cifras o citas.
- Un dato ausente no es cero; un perfil escrito no es una capacidad medida.

## Evidencias (SHA-256 al generar el paquete)

| Fichero | SHA-256 |
|---|---|
| `scripts/geo05_forense.py` | `5a6dd72767552f2d…` |
| `tests/test_geo05_forense.py` | `e6bc43baee4be3d1…` |
| `docs/datos/innivacion/forense-nov2026/noches-modelos.csv` | `2f5663f3e28871ca…` |
| `docs/datos/innivacion/forense-nov2026/noches-xema.csv` | `e44b8a7e33abed4c…` |
| `docs/datos/innivacion/forense-nov2026/evidencias.csv` | `bcc135e82a527292…` |
| `docs/GEO05-FORENSE-NOV2026.md` | `1a4c226f9717ec02…` |

## Reproducción

```bash
python -m unittest tests.test_geo05_forense -v
python scripts/geo05_forense.py --out-dir /tmp/fo && diff /tmp/fo/noches-xema.csv docs/datos/innivacion/forense-nov2026/noches-xema.csv
```

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | hecha |
| Pruebas sintéticas | 3 pruebas |
| Observaciones reales (retrospectivo) | XEMA 5 estaciones, 8 noches |
| Habilidad predictiva demostrada (prospectiva) | evaluación retrospectiva de 8 noches en 1 punto (Tosa): no demuestra habilidad |

## Criterios de aceptación

- reanálisis nunca usado como previsión
- testimonios sin fecha = PENDIENTE

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-D5/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
