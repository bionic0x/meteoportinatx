# H9 — Snowpack Digital Twin (experimental)

Independent from RC2/RC3 operation. Never publishes or modifies production.
Uses exact H7 mesh and one fresh coherent frozen NWP archive, rebuilding
H4/H5/H8 to bind model cycles and forcing. Model-column temperatures,
station precipitation (previous hour accumulation) and 10 m wind, no
spatial precipitation correction. Simulates representative median DEM
altitude and median Dec21 shaded potential for each OSM piste candidate,
not full piste area or measured pack. Initial state immediately before
first forecast interval is an explicit scenario: bare, 30 mm SWE at
300 kg/m3, or 90 mm SWE at 450 kg/m3. No observed initialization.

Natural phase: linear solid fraction from Tw -1 to +1 C. Precipitation
conserves water. Separate ice, liquid, solid volume; fresh snow density
120 kg/m3. Degree-hour melt (3.5 mm/C/day), additional absorbed direct
solar sensitivity with 0.5 transmission multiplier and albedo 0.75,
daily Dec21 potential distributed over nine fixed UTC daylight slots.
Rain sensible heat, empirical refreezing when cold, 5% liquid retention,
runoff and exponential compaction conserving mass. This is a reduced
mass/energy-index model, not a closed surface energy budget: no actual
clouds, longwave, turbulent flux, soil heat, sublimation or wind transport.
Unknown forcing invalidates cumulative state from that hour onward.

Machine patch: only controlled candidate associations from mapped
Masella gun inventory, use each gun's DEM height and same model column.
Central GEO05 parameters, 10 m model wind as proxy; no hydraulic cap,
verified machine model or operation schedule. Report average water and
energy per mapped gun, and retained mass over hypothetical 1500 m2 patch
per gun. This is not a piste depth or fleet production. No extrapolation
to unmapped guns or La Molina. Natural-only scenarios explicitly assume
no artificial deposition. All coefficients experimental.

Separate H9 viewer with UTC time, scenario, model, representative patch
depth/SWE, and user-entered energy cost sensitivity. Existing Ski
Economics remains separate; no opening, revenue or ticket recommendation.
No current observations, calibrated skill, or operational release.
