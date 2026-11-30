# B5: ampliación territorial del Pirineo (arquitectura multidominio)

**Estado (30-11-2026):** arquitectura preparada (`src/pirineo_dominios.py`). **Solo el dominio oriental se publica.**
Los occidentales quedan `preparado` hasta tener estaciones con metadatos y permiso, y la decisión del titular.

## 1. Dominios

| Id | Dominio | Estado | Papel | Vertientes | Régimen dominante (descriptivo) |
|---|---|---|---|---|---|
| `oriental` | Andorra, Cerdanya, Capcir, Puymorens | **activo** | **Referencia científica de SEPI** | Norte: Capcir, Puymorens, Ariège · Sur: Andorra, Cerdanya | Influencia mediterránea (levante, retorno del este) y entradas del norte por los collados |
| `aran` | Val d'Aran | preparado | Comparación: vertiente atlántica | Norte: Garona · Sur: Pallars (Bonaigua) | N y NW, precipitación de retención |
| `benasque` | Alta Ribagorza | preparado | Comparación: vertiente sur de alta montaña | Norte: Luchonnais · Sur: Benasque | Derrame del norte bajo la Maladeta y entradas del sur |
| `tena` | Valle de Tena | preparado | Comparación: vertiente sur occidental | Norte: Ossau · Sur: Tena | Derrame de NW por el Portalet |
| `jacetania` | Canfranc, Candanchú | preparado | Comparación: influencia atlántica directa | Norte: Aspe · Sur: valle del Aragón | Influencia atlántica por el Somport |

Las cajas geográficas son **aproximadas** (SUPUESTO, ±5 km) y no se solapan (lo comprueba una prueba). Solo
sirven para asignar estaciones con coordenadas. Los regímenes son una descripción de partida para el análisis,
**no** un resultado.

## 2. Reglas

1. **SEPI no se extiende.** `sepi_applicable()` es verdadero solo en `oriental`. Cubeta fría, umbrales de T_s e
   inversiones necesitan protocolo, datos y verificación propios en cada dominio.
2. **Sin posiciones inventadas.** Las 11 estaciones P1 de CYNP (Arán, Benasque, Tena, Aragón) quedan
   `PENDIENTE_METADATOS`. Se asignan a su dominio solo por la zona declarada, y nunca se dibujan ni se consultan
   hasta tener coordenadas del operador.
3. **Coherencia:** una estación cuyas coordenadas caen fuera del dominio de su zona queda `INCOHERENTE` y se revisa.
4. **Activación** (`can_activate`): exige las tres condiciones:
   - una decisión del titular registrada en el dominio;
   - un permiso vigente de la fuente;
   - al menos una estación con coordenadas en el dominio.

   La compilación publicada solo incluye los dominios `activo`.
5. **Comparación entre vertientes** (`compare_slopes`): un cuadro descriptivo por dominio y vertiente (n y mediana).
   Un dato ausente no cuenta. No es verificación ni inferencia.

## 3. Lo que falta para activar un dominio occidental

| Necesidad | Bloqueo |
|---|---|
| Coordenadas y metadatos de las estaciones P1 | **CYNP** (solicitud en `docs/OBS-SOLICITUDES.md`) |
| Estaciones oficiales de referencia (clase A) por dominio | Inventario de AEMET, Meteocat XEMA (Arán) y Météo-France a la otra vertiente. Pendiente; no se han elegido |
| Puntos de interés y transectos, relieve (DEM) del dominio | Trabajo de GEO, sin empezar |
| Avisos oficiales por zona | AEMET ya consulta «Pirineo oscense» (622201). Para Arán, Meteocat |
| Decisión del titular | Registrar en `DOMINIOS[<id>]["decision"]` |

## 4. Fuera de alcance

- No cambia la web ni el motor: ningún módulo publicado importa `pirineo_dominios` todavía.
- No selecciona episodios ni congela protocolos para los dominios nuevos.
