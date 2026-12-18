# RC1.3 — Atmospheric forcing / Forzamiento atmosférico

Conditional neutral bulk exchange adapter: explicit air/dewpoint temperature, Pa, m/s, horizontal shortwave and longwave W/m², hourly solid and liquid precipitation. Surface temperature, albedo, exchange coefficient and ground flux are hypotheses. No stability correction, terrain radiation, rain or prognostic surface solver. Missing radiation fails closed. Existing nwp_capture variables do not contain radiation; no live feed connected. Dewpoint convention must match the ice/water saturation approximation before real ingestion. Cold-pack vapor exchange remains unsupported by H10.2; this adapter does not bypass that gate. Synthetic tests only. No operational claims.

Adaptador experimental, no sustituye capturas reales ni transforma datos ausentes en cero. Pendiente contrato de unidades del proveedor, radiación, estabilidad, entalpía del vapor en manto frío y validación independiente.
