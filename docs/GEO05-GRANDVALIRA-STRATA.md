# GEO-05 — Grandvalira spatial pilot / piloto espacial

Frozen 573 OSM candidates from source blob `9697ba1f1ec7fd827e23e1fe4fc6991870b524b1`. Independent read of all 573 CSV rows: 17 nonempty elevation/aspect strata; only 11 include a controlled geometric piste association. Cardinal bins are half-open, centered on N/E/S/W, with slope <5° classified FLAT. Elevation bins are 200 m half-open intervals. These are exploratory design choices, not calibrated terrain units.

| Elevation m | N | E | S | W | FLAT | Total | Controlled |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1600–1800 | 6 | 0 | 0 | 0 | 0 | 6 | 0 |
| 1800–2000 | 28 | 0 | 0 | 1 | 0 | 29 | 2 |
| 2000–2200 | 55 | 27 | 0 | 61 | 4 | 147 | 26 |
| 2200–2400 | 103 | 61 | 27 | 75 | 5 | 271 | 33 |
| 2400–2600 | 46 | 18 | 18 | 31 | 7 | 120 | 10 |

Run `python scripts/geo05_grandvalira_strata.py` from repository root; the input blob is checked before classification. Select a deterministic nearest-median-elevation candidate for each stratum, and separately for the controlled subset when present; not a statistically representative sample. Future paired profile/Tw/wind/solar replay must preserve unsupported strata, original source/model cycles and association uncertainty. No substitution of PBF or operator inventory, no inferred sectors or hydraulic connectivity, no production or deployment changes.

ES: los 573 son candidatos OSM, no máquinas verificadas. Los 71 asociados geométricamente no acreditan conexión hidráulica ni pertenencia operativa. El piloto no autoriza extrapolación a todo el dominio. Atribución: © OpenStreetMap contributors, ODbL.
