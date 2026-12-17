# ALP-02 — Topology candidates / Candidatos topológicos

## Replay / Reproducción
    python3 scripts/alp_topology.py --out /tmp/alp-topology.json
    python3 -m unittest discover -s tests -p test_alp_topology.py -v

Uses archived GEO-05 OSM data from 2026-11-30, not a new Overpass request.
Records SHA-256 of both inputs, ODbL attribution, candidate ways and shared
vertices. Coordinates are exact; intersections at unshared coordinates and
nearby endpoints are not automatically connected. Closed rings may represent
piste areas rather than axes; unnamed ways are excluded from this first pass.
The counts can overlap; they are not numbers of official pistes.

## Independent inspection of archived inputs (2026-12-17)
| Metric | Masella | La Molina |
|---|---:|---:|
| Piste objects | 105 | 65 |
| Closed ways | 1 | 2 |
| Unnamed ways | 10 | 4 |
| Eligible named open lines | 95 | 60 |

155 unique eligible OSM ways; 226 exact shared vertices between distinct ways;
zero exact shared vertices across the two input domains. The latter is a
coverage/representation limitation, not evidence that the actual ski link is absent.
Four ways named Dues Estacions appear in Masella:
312370632, 312372627, 1482300561, 1482300562. None appears by that exact name
in the La Molina extract. Do not join by name or infer travel direction.

## Operator evidence / Evidencia oficial (consulted 2026-12-17)
- https://www.masella.com/ca/paginas/condicions-generals-abonaments-temporada :
  Dues Estacions is the common sector; crossings are signposted. A return pass
  of EUR 8 is described for crossing with a single-resort pass, not as a
  guarantee or rescue service for weather closures.
- https://pirineu365.cat/es/lamolina/estacion/alp2500/ : identifies the
  Cadí-Moixeró gondola connection. Its aggregate of 1,100 snow guns differs
  from the external audit; do not reconcile or infer a La Molina count.
- https://www.masella.com/es/paginas/mapa-pistas and
  https://pirineu365.cat/es/lamolina/estacion/mapa-de-pistas/ :
  operator map entry points for manual review.

## Next gates / Siguientes controles
Acquire aerialway lines/stations with original OSM node IDs, directions and
operator crosswalk. Review area geometries and junctions in the shared sector
against the official map, then sample the existing DEM at candidate endpoints
and along slopes. Elevation difference is not itself proof of allowed travel.
Only reviewed directional edges with documented access nodes may enter the
operational graph; operating states require separate time-stamped operator data.
No live or safe-return claims, no inferred closed link, no automatic routing.
