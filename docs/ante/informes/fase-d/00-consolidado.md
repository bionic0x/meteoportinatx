# Revisión independiente Ante/NEXUS · Fase D (GEO-05) · consolidado

**Ejecución:** 2-dic-2026. Seis subagentes, uno por paquete (VI-D1 a VI-D6), cada uno arrancado con su perfil del toolkit `bionic0x/Ante-agency-agents@9c54ba227875`. Cada agente comprobó por sí mismo el SHA-256 de su perfil.

Todos trabajaron en **solo lectura** sobre un checkout limpio de main `6c473aa` y, según sus informes, el `git status` quedó vacío al final. Los informes originales, con los comandos ejecutados y su salida, están junto a este documento. Este consolidado los resume; no los sustituye.

## Veredictos

| Paquete | Disciplina | Perfiles | Veredicto | P0 | P1 |
|---|---|---|---|---|---|
| VI-D1 | GIS | gis-spatial-data-scientist, gis-qa-engineer | Acepta con reservas | 0 | 1 |
| VI-D2 | Física atmosférica | meteo-convective-nowcasting-analyst, specialized-model-qa | Acepta con reservas | 0 | 4 |
| VI-D3 | Hidráulica | specialized-civil-engineer, academic-statistician | Acepta con reservas | 0 | 3 |
| VI-D4 | Física de la nieve | specialized-model-qa, academic-statistician | Acepta con reservas | 0 | 4 |
| VI-D5 | Forense | testing-evidence-collector, strategic-red-team, academic-statistician | Acepta con reservas | 0 | 4 |
| VI-D6 | QA independiente | testing-reality-checker, specialized-strategic-assurance-lead | Acepta con reservas | 0 | 4 |

## Hallazgos comprobados por el coordinador (no solo por el agente)

- **D1-01 / D6-01:** `SEPI-GEO-05.md` presentaba 950 y 1640 (m³/h de caudal) como número de cañones. Confirmado en `agregados-20261130.csv:9-10`. **Corregido.**
- **D5-01 / D6-02:** la «mediana de 4 modelos» del forense era de 3, porque ECMWF figuraba UNKNOWN en `noches-modelos.csv`. Confirmado. **Corregido el texto.** Queda pendiente reconstruir con los 4 modelos.
- **D4-02:** la capa de conservación ignoraba el techo hidráulico (`geo05_simulador.py:224`). Confirmado. **Corregido.**
- **D2 / D6:** la «mediana» de E3 era el valor central superior. Confirmado. **Corregido.**

## Correcciones aplicadas en el mismo PR

D1-01, D3-01 (motivo), D3-02 (techo prorrateado), D4-01 (pérdida absoluta), D4-02, D4-04 y D6-05 (UNKNOWN), D5-03 (noches PARCIAL), D5-04 (hipótesis retirada), D5-05 (F03 inestable), D6-02, D6-03 y D6-04 (Overpass versionado, ruta relativa).

## Pendiente: lo que la revisión descubre y este PR no arregla

| ID | Qué | Va a |
|---|---|---|
| D2-01 | Superficie de los modelos *seamless* que no corresponde a la fuente de la T a 2 m | F2 |
| D2-02 | Inversión superficial interpolada como aire libre (sesgo frío arriba) | F2 |
| D2-03 | No está demostrado que el perfil resuelva el 28–29-nov; hacen falta perfiles archivados | F1 + F2 |
| D4-03 | Doble cómputo radiación + grado-día; falta la onda larga | F4 (nivología) |
| D5-02 | Previous Runs no determinista entre ejecuciones | F5 |
| D1-02 | Candidatas de pista por punto medio | F7 |
| D3-03 | Masella: la muestra de 1.739–2.263 m no cubre 1.600–2.535 m | F6 |
| P2 varios | Ver informes | backlog |

## Disciplinas sin perfil especializado en el toolkit

- **Nivología / física de la nieve:** sin perfil. VI-D4 usó QA de modelos y estadística, y declara lo que necesita un nivólogo humano: compactación, erosión, albedo, onda larga, geometría de montículos, η de campo y rehielo.
- **Ingeniería hidráulica de innivación:** sin perfil. VI-D3 usó ingeniería civil (estructuras y geotecnia).
- **Meteorología de montaña e inversiones:** el único perfil meteo es de **convección**. VI-D2 lo usó como el más próximo.
- **Cumplimiento y licencias de datos** (Open-Meteo, XEMA/Meteocat, ODbL): el perfil `support-legal-compliance-checker` existe, pero **no se ha ejecutado**.

## Estado honesto

Un perfil escrito no es una capacidad medida. Estos veredictos son revisiones de agentes de IA, no de especialistas humanos acreditados. Ninguna revisión concede autoridad para publicar v0.7 ni para cambiar pesos operacionales.
