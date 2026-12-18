# RC1.5 — Strict forcing units / Unidades de forzamiento

Solid SWE accepts explicit mass or water-equivalent units, or snow depth with separately supplied fresh density. No default density. Phase closure is checked, not inferred from provider rain alone. Cumulative downward radiation conversion requires same model, point, variable and cycle, exact consecutive hourly validity and nondecreasing cumulative J/m2. Reject resets, interval means and gaps. Provider-specific metadata and actual source acquisition still required; no automatic ingestion, no live replay. Tests synthetic. 
