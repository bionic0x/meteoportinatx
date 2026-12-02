# Paquete de evidencias · VI-D1 · GIS: OSM, DEM y asociación cañón-pista

**PR:** #126
**Estado:** EJECUTADO 2026-12-02 · ACEPTA CON RESERVAS (0 P0, 1 P1) · informe docs/ante/informes/fase-d/VI-D1.md. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Verificar pertenencia por polígono (solo name), umbrales D_MAX/MARGEN, motivos de ambigüedad y muestreo del DEM GLO-30 (cota, pendiente, orientación, TPI, Sx, radiación). Buscar cualquier asignación al vecino más próximo sin control.

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `gis-spatial-data-scientist` | `gis/gis-spatial-data-scientist.md` | `03254a9fa2a95228` |
| `gis-qa-engineer` | `gis/gis-qa-engineer.md` | `f7247c7df478d963` |
| `testing-reality-checker` | `testing/testing-reality-checker.md` | `6d32fcdb114233e1` |

Arranque de cada especialista: «Lee primero tu perfil `/tmp/ante/<ruta>` y adopta su método y formato de salida». Reglas comunes:

- Solo lectura: no editar código, no fusionar, no publicar, no tocar credenciales ni pesos.
- Cada hallazgo: ID, severidad P0/P1/P2, evidencia (fichero:línea, medida o captura), recomendación y esfuerzo S/M/L.
- Marcar cada afirmación como OBSERVADO, SUPUESTO o UNKNOWN. Prohibido inventar datos, cifras o citas.
- Un dato ausente no es cero; un perfil escrito no es una capacidad medida.

## Evidencias (SHA-256 al generar el paquete)

| Fichero | SHA-256 |
|---|---|
| `scripts/osm_estaciones.py` | `260d6593d19e46f1…` |
| `tests/test_osm_estaciones.py` | `8d9a2e43a2d66a7c…` |
| `scripts/geo05_relieve.py` | `e2bfc30459f3d6d7…` |
| `tests/test_geo05_relieve.py` | `e7b72b868bb30d50…` |
| `docs/datos/innivacion/osm/resumen.json` | `379e0b7ba15cbe4c…` |
| `docs/datos/innivacion/osm/grandvalira-canones-relieve.csv` | `b6d2615337817651…` |
| `docs/datos/innivacion/osm/masella-canones-relieve.csv` | `1d32f37cf6db44d3…` |
| `docs/datos/innivacion/cobertura-oficial.csv` | `f94670681a02f393…` |
| `docs/SEPI-GEO-05.md` | `a5569ddd7b55aaef…` |

## Reproducción

```bash
python -m unittest tests.test_osm_estaciones tests.test_geo05_relieve -v
python scripts/osm_estaciones.py --desde <overpass.json del artefacto> --out-dir /tmp/re && diff -r /tmp/re docs/datos/innivacion/osm
```

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | hecha |
| Pruebas sintéticas | 8 + 4 pruebas |
| Observaciones reales (retrospectivo) | OSM 30-nov (clase C), sin validar con ortofoto |
| Habilidad predictiva demostrada (prospectiva) | no aplica |

## Criterios de aceptación

- ningún cañón fuera de límite asignado
- operator no decide estación
- 0 en OSM nunca presentado como 0 real

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-D1/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
