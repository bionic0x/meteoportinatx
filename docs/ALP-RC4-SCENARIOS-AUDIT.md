# RC4-D/E/F — experimental scenario and engineering audit

Separate from RC4-A/C station validation. No parameter tuning, no
opening prediction or operational merge. D: SWE mass balance only.
Natural and technical snow inputs are explicitly supplied in mm
water equivalent. Melt uses 2/3.5/5 mm per C day sensitivity inherited
from GEO-05; hourly positive degree contribution, capped by available
mass, allocated proportionally to two stocks. Zero snow is not missing
snow; unknown initial state or forcing propagates. Density is never
derived from depth; only optional explicitly assumed density, held
constant, permits illustrative depth. Rain/drainage/refreezing,
energy balance, redistribution and settlement are not modeled.
No measured inputs or calibrated snow forecast in the synthetic replay.

E: same-date operator declaration must be independently reparsed from
raw bytes with the original capture manifest. Conflicting declared
km, undated FGC and missing domains remain unknown. No aggregation of
Alp 2500 from component totals. Use canonical itinerary evaluator with
explicit ticket/eligibility, travel costs and dated km-days; missing
days block cost per available km-day. Actual live price and access
are not verified. The demo uses hypothetical prices, not offers.

F: automated engineering audit on the exact RC3.3 preview from
workflow 50038750223: desktop 1280, mobile 390 and reflow 320 CSS
pixels, keyboard skip target, bilingual anchor navigation, external
requests/page errors, harmless markup injection as text, 240
synchronous draw durations (not FPS or hardware-independent
performance), screenshots. A browser screenshot and timing cannot
certify WCAG or constitute a pentest. Independent NEXUS room, human
keyboard flow and screen reader, review of deployment headers and
dependency vulnerabilities remain separate. No agents deployed.
