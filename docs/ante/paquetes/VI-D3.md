# Paquete de evidencias · VI-D3 · Ingeniería hidráulica: bombeo, caudales y presión

**PR:** #128
**Estado:** EJECUTADO 2026-12-02 · ACEPTA CON RESERVAS (0 P0, 3 P1) · informe docs/ante/informes/fase-d/VI-D3.md. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Revisar techo de caudal simultáneo, escalado muestra→flota, energía (máquina + bombeo) y que ningún caudal de fabricante se haya inventado (TechnoAlpin/MND no publican caudal). Hueco: no hay perfil de hidráulica de innivación.

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `specialized-civil-engineer` | `specialized/specialized-civil-engineer.md` | `37c9c37511345799` |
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
| `scripts/geo05_simulador.py` | `7bb468d6bc0c9a16…` |
| `tests/test_geo05_simulador.py` | `3c62f40bbb49025b…` |
| `docs/datos/innivacion/fichas-fabricantes.csv` | `90d10816a14229a8…` |
| `docs/datos/innivacion/agregados-20261130.csv` | `2945e2c0e322a668…` |
| `lab/v07/datos/simulacion.json` | `0d10ac933121c270…` |

## Reproducción

```bash
python -m unittest tests.test_geo05_simulador -v
python scripts/geo05_simulador.py
```

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | hecha |
| Pruebas sintéticas | 6 pruebas |
| Observaciones reales (retrospectivo) | ninguna (sin telemetría de estación) |
| Habilidad predictiva demostrada (prospectiva) | ninguna |

## Criterios de aceptación

- cada supuesto con motivo
- hidraulica_UNKNOWN donde no hay dato
- flota solo con cifra clase A

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-D3/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
