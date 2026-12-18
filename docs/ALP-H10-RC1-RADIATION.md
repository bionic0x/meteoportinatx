# RC1.4 — Radiation probe / Sonda radiativa

Independent research-only acquisition of hourly shortwave, direct and diffuse radiation and supporting meteorology for four explicitly requested deterministic models. Exact raw bytes and local receipt archived outside the repository. UTC hourly axis, units and null coverage audited per field. No cycle verification yet; no live claim or conversion to snowpack forcing. Provider solar radiation refers to the previous hour; terrestrial solar radiation is not atmospheric downward longwave. Do not substitute it. No snowfall depth-to-SWE conversion is assumed.

Sources: https://open-meteo.com/en/docs ; https://open-meteo.com/en/docs/meteofrance-api ; https://open-meteo.com/en/docs/dwd-api . Direct/diffuse radiation may be derived by provider depending on model. Model coverage requires actual captures.

Captura experimental independiente. Pendiente comprobar disponibilidad real, ciclo, normalización física, onda larga descendente de fuente adecuada y acoplamiento H10.2. No cambia nwp_capture ni RC3/RC4. Tests sintéticos.
