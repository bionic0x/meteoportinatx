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

## Recorded audit results, 17 Dec 2026

Workflow 50084853476 passed. Artifact 17130378130, SHA256
dda7efc089659fa38e35fed6306b02b74ad99f556ef263fc8b9a5eae477cd71d.
Archive CRC and digest verified independently. Synthetic pack: 35 mm
initial plus additions before melt (30+5), 34/33.25/32.5 mm final SWE
for low/central/high melt. No measured initial state or density.
Dated operator replay: Masella 12 km declared 17 Dec; La Molina 18 Dec
unknown. Two-day hypothetical tickets 124.80 EUR including travel,
pass alternative 110.80 EUR; cost per available km-day null.

Browser 1280/390/320: no document overflow, no page errors, no external
requests during tested flow, keyboard skip link focused main. Harmless
markup inserted as text. 240 synchronous redraws at mobile viewport
on CI runner: median 125.6ms, p95 142.2ms, max 183.1ms, 240/240 >50ms.
Not FPS or a physical mobile device benchmark. Cache static projected
terrain faces/layer and redraw only dynamic paths; repeat exact test.
Visual screenshots: overview distinguishes archived/operator claims;
mobile 3D controls remain busy (solar/wind controls visible in Tw),
machine-readable model and UTC strings; sticky nav clipped internally;
tariff IDs instead of human names, source links abut conditions and
long inventory precedes calculator. No full manual flow or screen
reader audit. Prior general Python 3.10 failed on ISO Z parsing;
normalize suffix to +00:00 without loosening timezone checks.
