# H10.8 — Ski calendar / Calendario de esquí

Experimental ten-day calendar optimization, one visit per day, exact visit count and budget. Explicit daily tickets, owned pass (sunk cost excluded from marginal decision), or new pass purchase. Reuses alp_economics for comparison. Weighted utility combines available km, user-supplied quality/risk scores (0–1) and travel hours. No calibrated forecast or ranking by default: every future input must be an explicit hypothesis. Missing inputs excluded and recorded, never interpreted as zero. Bounded exact enumeration; SEARCH_LIMIT does not certify optimality.

No usa partes antiguos como disponibilidad futura ni verifica tarifas, derechos de forfait, rutas o calidad real. No integra automáticamente H10.7 ni NWP, no añade dashboard todavía. La utilidad depende de pesos proporcionados por el usuario; no equivale a bienestar medido. No modifica RC3/RC4. Tests sintéticos.
