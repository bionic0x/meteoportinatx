# H2 — PORTUS and HF radar measurement freshness (11 November 2026)

**Language / Idioma:** [Español](H2-MARINE-FRESHNESS.md) · English

## Risk addressed

A valid network cache is not a recent observation. `cached_source` can return `status="ok"` for a measurement with an old `data_time`. A textual `STALE` warning for a buoy did not stop its wave height from contributing to the observed level.

## Implemented contract

- `status` describes the connector result; it is **not** synonymous with live data.
- `freshness = FRESH | STALE | UNKNOWN` is calculated from the explicitly UTC-zoned measurement time, **never** `fetched_at` or cache age.
- `FRESH`: age between −10 minutes and the family limit. `STALE`: older or more than 10 minutes in the future. `UNKNOWN`: missing/invalid time or time zone, or failed source.
- Provisional conservative limits, **not provider SLAs**: **generic PORTUS 120 min; PORTUS waves 120 min; wind 60 min; sea level 120 min; SOCIB HF radar 90 min**. Calibrate against each product's observed cadence.
- One PORTUS response can have **STALE waves**, **FRESH wind** and **FRESH sea level**. A provider-wide date is insufficient.
- `mar_boyas` and `viento_estaciones` use only samples whose timestamp is FRESH for their respective quantity. Stale data do not add to a level, validate coverage or imply calm.
- `sea_model_check` omits stale wave samples even if PORTUS remains available for other variables. Since #8 it only compares paired model and buoy values (same buoy, same time ±30 min); the result is published in `pareo_modelo` (see below).
- Public `core` retains only `name/status/data_time`, freshness label, age, limit and the three allowed family states; it never exports payloads or private source details.

## Public field `pareo_modelo` (#8)

Only the `mar_boyas` channel in `core.json` carries this field; no other `metrics` data is published:

```json
"pareo_modelo": {
  "estado": "PAIRED" | "NO_COMPARABLE",
  "pares": [{"boya": "Boya Dragonera", "t": "<ISO 8601 with time zone>", "obs_hs": 4.01, "mod_hs": 1.73}]
}
```

- `PAIRED`: at least one buoy/model pair at the same buoy and time (±30 min). `obs_hs` (measured) and `mod_hs` (model) in metres, rounded to 2 decimals; `t` is the buoy reading time.
- `NO_COMPARABLE`: the engine ran the pairing and found no valid pair; `pares` is empty.
- **Missing field = UNKNOWN**: pairing was not computed or failed validation. It is not `NO_COMPARABLE` and does not mean calm sea.
- The backend public projection (`_public_view`) revalidates it: state from the fixed set, buoy from `CFG["portus_buoys"]`, ISO time with zone and finite numbers ≥ 0. A `PAIRED` without any valid pair is omitted.
- The Sea tab shows one text line with the result below the buoy table. It is an experimental diagnostic, not a warning or navigation guidance.
- Tests (`tests/test_backend.py`, `SeaPairingPublication`) are synthetic. The real `PAIRED` case is **still to be checked** in the published `core.json` after the next Pages cycle.

## Synthetic tests

`tests/test_marine_freshness.py` covers an HF cache valid at download time but stale at measurement time, summer/winter with the repeated local hour on 25 October, timezone-free and future timestamps, provider failure, stale extreme vs fresh modest waves, absent wind with a fresh tide gauge, and safe public projection.

## Limitations and next iteration

This patch does not audit PORTUS cadence live, determine storm probability or change institutional warnings, official thresholds, Render or the production backend. `radar_hf` measures regional Ibiza Channel currents: it is not itself a measurement at Portinatx and does not enter alarm fusion.

Issue #22 still requires checking limits against real data, historical monitoring of cadence changes, and per-station status. The buoy/model comparison is corrected under #8 (see `pareo_modelo`).
