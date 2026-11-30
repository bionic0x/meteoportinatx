# Paquete de evidencias · VI-B5 · Multidominio

**PR:** #116
**Estado:** PREPARADO — sin ejecutar. **Toolkit:** `bionic0x/Ante-agency-agents@9c54ba227875`.

## Objetivo

Revisar cajas, vertientes y regímenes; desafiar cualquier extensión de SEPI.

## Especialistas y encargo

| Perfil | Ruta en el toolkit | SHA-256 (16) |
|---|---|---|
| `academic-geographer` | `academic/academic-geographer.md` | `4acf4a6ee6ae96ce` |
| `gis-spatial-data-scientist` | `gis/gis-spatial-data-scientist.md` | `03254a9fa2a95228` |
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
| `src/pirineo_dominios.py` | `961a0daca10d43d0…` |
| `docs/PIRINEO-MULTIDOMINIO.md` | `8d29ee4fa07f2ca0…` |

## Separación de resultados

| Clase | Estado declarado |
|---|---|
| Implementación | no declarado en el registro |
| Pruebas sintéticas | no declarado en el registro |
| Observaciones reales (retrospectivo) | no declarado en el registro |
| Habilidad predictiva demostrada (prospectiva) | no declarado en el registro |

## Criterios de aceptación

- sepi_applicable solo oriental
- ninguna posición inventada

## Salida esperada

Un informe por especialista en `docs/ante/informes/VI-B5/<slug>.md`, y un informe consolidado del verificador (`testing-reality-checker`), que no puede haber construido lo que verifica.
