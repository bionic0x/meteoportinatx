# Paquete de evidencias · VI-D6 · QA independiente: reproducibilidad y cifras inventadas

**PR:** —
**Estado:** EJECUTADO 2026-12-02 · ACEPTA CON RESERVAS (0 P0, 4 P1) · informe docs/ante/informes/fase-d/VI-D6.md. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Recorrer #125–#129 buscando cifras sin fuente, coordenadas o modelos de máquina inventados, UNKNOWN convertido en cero y resultados no reproducibles.

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `testing-reality-checker` | `testing/testing-reality-checker.md` | `6d32fcdb114233e1` |
| `specialized-strategic-assurance-lead` | `specialized/specialized-strategic-assurance-lead.md` | `c13d8e16b60c0bfa` |
| `strategic-red-team` | `specialized/strategic-red-team.md` | `b01a3b0c0a958245` |

Arranque de cada especialista: «Lee primero tu perfil `/tmp/ante/<ruta>` y adopta su método y formato de salida». Reglas comunes:

- Solo lectura: no editar código, no fusionar, no publicar, no tocar credenciales ni pesos.
- Cada hallazgo: ID, severidad P0/P1/P2, evidencia (fichero:línea, medida o captura), recomendación y esfuerzo S/M/L.
- Marcar cada afirmación como OBSERVADO, SUPUESTO o UNKNOWN. Prohibido inventar datos, cifras o citas.
- Un dato ausente no es cero; un perfil escrito no es una capacidad medida.

## Evidencias (SHA-256 al generar el paquete)

| Fichero | SHA-256 |
|---|---|
| `docs/datos/innivacion/fichas-fabricantes.csv` | `90d10816a14229a8…` |
| `docs/datos/innivacion/cobertura-oficial.csv` | `f94670681a02f393…` |
| `docs/datos/innivacion/agregados-20261130.csv` | `2945e2c0e322a668…` |
| `docs/INNIVACION-INVENTARIO.md` | `b5eaf48bf7b8e2f0…` |
| `docs/SEPI-GEO-05.md` | `a5569ddd7b55aaef…` |
| `docs/SNOWMAKING-INTELLIGENCE.md` | `b0b327c7691ffd54…` |
| `docs/GEO05-FORENSE-NOV2026.md` | `1a4c226f9717ec02…` |

## Reproducción

```bash
python scripts/integrity.py --check
python -m unittest discover -s tests -p 'test_*geo05*' -v
```

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | hecha |
| Pruebas sintéticas | ver VI-D1..D5 |
| Observaciones reales (retrospectivo) | ver VI-D5 |
| Habilidad predictiva demostrada (prospectiva) | ninguna |

## Criterios de aceptación

- toda cifra con URL o marca SUPUESTO/UNKNOWN
- manifiesto SHA256SUMS coherente

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-D6/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
