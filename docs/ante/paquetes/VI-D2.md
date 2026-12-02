# Paquete de evidencias · VI-D2 · Física atmosférica: microclima y bulbo húmedo

**PR:** #127
**Estado:** EJECUTADO 2026-12-02 · ACEPTA CON RESERVAS (0 P0, 4 P1) · informe docs/ante/informes/fase-d/VI-D2.md. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Revisar interpolación en el perfil del modelo (2 m + 850–700 hPa), tratamiento bajo superficie, ecuación psicrométrica a presión de cota, escenarios de enfriamiento en hondonadas y factor de viento. Contrastar con el hallazgo forense de inversión (E5).

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `meteo-convective-nowcasting-analyst` | `gis/meteo-convective-nowcasting-analyst.md` | `945d268893d2a24f` |
| `specialized-model-qa` | `specialized/specialized-model-qa.md` | `effef0d607e8955f` |
| `testing-reality-checker` | `testing/testing-reality-checker.md` | `6d32fcdb114233e1` |

Arranque de cada especialista: «Lee primero tu perfil `/tmp/ante/<ruta>` y adopta su método y formato de salida». Reglas comunes:

- Solo lectura: no editar código, no fusionar, no publicar, no tocar credenciales ni pesos.
- Cada hallazgo: ID, severidad P0/P1/P2, evidencia (fichero:línea, medida o captura), recomendación y esfuerzo S/M/L.
- Marcar cada afirmación como OBSERVADO, SUPUESTO o UNKNOWN. Prohibido inventar datos, cifras o citas.
- Un dato ausente no es cero; un perfil escrito no es una capacidad medida.

## Evidencias (SHA-256 al generar el paquete)

| Fichero | SHA-256 |
|---|---|
| `scripts/geo05_microclima.py` | `504fc41fe9920fd5…` |
| `tests/test_geo05_microclima.py` | `4b35d611bef913bf…` |
| `src/weather_core.py:wet_bulb_psychro` | `615d09c7bf08cbe3…` |
| `lab/v07/innivacion.js` | `69d6d25e9d8c6092…` |
| `docs/SNOWMAKING-INTELLIGENCE.md` | `b0b327c7691ffd54…` |
| `docs/GEO05-FORENSE-NOV2026.md` | `1a4c226f9717ec02…` |

## Reproducción

```bash
python -m unittest tests.test_geo05_microclima -v
```

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | hecha |
| Pruebas sintéticas | 5 pruebas |
| Observaciones reales (retrospectivo) | ninguna verificación del perfil contra estación todavía |
| Habilidad predictiva demostrada (prospectiva) | ninguna |

## Criterios de aceptación

- inversiones del modelo conservadas
- bajo_superficie marcado y contado
- clases declaradas sin calibrar

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-D2/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
