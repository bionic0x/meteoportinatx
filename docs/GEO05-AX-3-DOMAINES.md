# GEO-05 · Ax 3 Domaines / Ariège
17-12-2026 · ES / EN summary below.

## Estado y alcance
Pirineo V2 ya incluye el POI de Ax (42.7008, 1.8139; referencia comercial 1400–2400 m) y DEM hasta 42.80 N. No duplicar el motor. GEO-05 amplía la clasificación OSM a una décima estación. La extracción del 30-11 dejó 141 puntos fuera de los nueve límites, principalmente en Ax; **no equivale a 141 cañones de Ax**. Reprocesar el bruto archivado o consultar Overpass y conservar atribución ODbL, fecha y hash. El límite debe identificarse por nombre y geometría; no usar proximidad ni operador. Si falta, UNKNOWN.

## Inventario candidato (no verificado)
Origen: informe aportado por el usuario, Review exhaustiva de Ax 3 Domaines (2026–2027). No es fuente primaria. Valores no habilitados en simulación:
- Bonascre 1380–2007 m; Saquet 1800–2296 m; Campels 1559–2346 m. Límites y puntos sectoriales por validar.
- 286–300 innivadores, cuatro fábricas, 35 ventiladores desde 2020; 250000–280000 m³ de agua/temporada; balsa Saquet 45000 m³. Caudal simultáneo, curvas fabricante, potencia y otras reservas UNKNOWN.
- Cobertura 42/98 ha y 20/74 km: denominadores distintos. Kilometraje comercial 80 km, auditado 74 km, cartografiado 51 km: no fusionar.
- Desnivel candidato 966 m; verificar itinerario conectado, cotas DEM y sentido de circulación. El telecabina desde el pueblo no es descenso esquiable.
- 420 cm/año de Skiinfo: serie no homogeneizada; no usar como climatología calibrada.
- Plan de remontes futuro: separar anuncio, licitación, adjudicación y puesta en servicio.

Fuentes a recuperar: Chambre régionale des comptes Occitanie (2023), operador Ax/Ariège Grand Air, fichas fabricantes, Météo-France/S2M y OSM. Registrar URL original, página, fecha y unidad antes de elevar evidencia.

## Entregas y aceptación
| Entrega | Criterio |
|---|---|
| AX-E1 inventario | Identidad, fuente y unidad por magnitud; UNKNOWN no convertido en cero |
| AX-E2 OSM/DEM | Reproceso reproducible; comparar las nueve estaciones previas, conservación de puntos, límites y ambigüedades; comprobar cobertura DEM y horizonte 5 km antes de calcular Sx/radiación |
| AX-E3 microclima | Polígonos/puntos sectoriales verificados; Tw horaria por cota, perfil térmico, inversión, viento, radiación; no asumir gradiente fijo |
| AX-E4 simulador | Curvas fabricante verificadas; conservación de masa y energía, caudal simultáneo y almacenamiento; escenarios etiquetados, sin estimar producción real sin datos N2 |
| AX-E5 forense/SEPI | Capturas prospectivas congeladas, validación independiente N1/N2, S2M frente a estaciones; Brier y climatología/persistencia |
| AX-E6 grafo | Conectividad y desnivel de pistas con DEM, sin convertir inventario OSM en apertura oficial |
| AX-E7 operación | Previsión 10–15 días por sector, fracciones de miembros y dispersión; apertura y espesores solo del operador con fecha |

Hipótesis a contrastar: mayor acumulación con N/NW pero mayor vulnerabilidad térmica en base; bosque como abrigo, Campels como terreno de redistribución eólica. No son resultados calibrados.

## English summary
Ax already has a weather point in Pirineo V2. This extension adds controlled OSM resort classification only. Candidate technical figures are unverified and must not feed production estimates. Sector boundaries, DEM coverage, manufacturer curves, water and energy constraints, independent forecast validation and operator-reported openings remain acceptance gates.
