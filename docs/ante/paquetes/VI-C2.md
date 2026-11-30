# Paquete de evidencias · VI-C2 · Ciclos contra proveedores y GRIB de DWD

**PR:** #119
**Estado:** PREPARADO — sin ejecutar. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Comprobar los estados de ciclo, la reproducibilidad del GRIB y la honestidad de la Td derivada (qv nivel 74 frente a 2 m).

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `meteo-convective-nowcasting-analyst` | `gis/meteo-convective-nowcasting-analyst.md` | `945d268893d2a24f` |
| `specialized-model-qa` | `specialized/specialized-model-qa.md` | `effef0d607e8955f` |
| `engineering-data-engineer` | `engineering/engineering-data-engineer.md` | `3f6f629f0e4e00a0` |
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
| `scripts/provider_cycles.py` | `e3d1a1ded5d4952d…` |
| `scripts/dwd_icon_eu_eps.py` | `88cebbf1f64d3e73…` |
| `docs/NWP-PROVEEDORES.md` | `1ce1aa7f608ae4b9…` |
| `docs/datos/nwp-proveedores/ciclos-20261130.json` | `81843ebae61af31b…` |
| `docs/datos/nwp-proveedores/icon-eu-eps-dwd-2026113012-paso12.json` | `898b42041075d3f7…` |

## Reproducción

```bash
python -m unittest tests.test_provider_cycles tests.test_dwd_icon_eu_eps -v
python scripts/provider_cycles.py
```

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | hecha |
| Pruebas sintéticas | 9 pruebas |
| Observaciones reales (retrospectivo) | un ciclo DWD real y la comparación de ciclos real; Td SIN validar frente a observación |
| Habilidad predictiva demostrada (prospectiva) | ninguna demostrada |

## Criterios de aceptación

- un PROVEEDOR_UNKNOWN nunca confirma
- la Td recortada se marca
- ninguna Tw de DWD entra en nada cuantitativo sin validar

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-C2/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
