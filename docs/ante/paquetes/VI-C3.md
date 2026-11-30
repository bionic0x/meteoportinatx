# Paquete de evidencias · VI-C3 · Campos 2D, frentes diagnósticos y perfiles (ASI-01)

**PR:** #120
**Estado:** PREPARADO — sin ejecutar. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Revisar θe, gradiente, TFP y máscara frontal (umbral sin calibrar, 850 hPa bajo terreno) y la honestidad de la representación.

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `gis-spatial-data-scientist` | `gis/gis-spatial-data-scientist.md` | `03254a9fa2a95228` |
| `meteo-convective-nowcasting-analyst` | `gis/meteo-convective-nowcasting-analyst.md` | `945d268893d2a24f` |
| `engineering-data-visualization-engineer` | `engineering/engineering-data-visualization-engineer.md` | `0f5b5391f82aa98c` |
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
| `scripts/atmos_fields.py` | `6f9a167732b97370…` |
| `tests/test_atmos_fields.py` | `f5d18dcbd24843d7…` |
| `docs/ASI-CAMPOS.md` | `679ffe67ec9dc560…` |
| `lab/v07/datos/campos.json` | `bb2291619ff2605c…` |

## Reproducción

```bash
python -m unittest tests.test_atmos_fields -v
```

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | hecha |
| Pruebas sintéticas | 5 pruebas |
| Observaciones reales (retrospectivo) | campos reales de ICON-EU generados en Actions (no son observaciones) |
| Habilidad predictiva demostrada (prospectiva) | ninguna demostrada |

## Criterios de aceptación

- un dato ausente es null
- no hay frente bajo el terreno
- el umbral se declara sin calibrar

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-C3/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
