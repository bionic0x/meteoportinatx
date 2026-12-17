# H6 — Diagnose, extend and integrate

H5 run 50017900481 succeeded. GFS profiles: 232 hours for all 155
candidate piste ways; ECMWF profiles: zero complete piste-hours.
GEFS and ECMWF ensembles each support nine complete 24-hour blocks
at four reference points. No tenth complete block. Regression passed;
fresh aerialway acquisition failed independently.

H6 adds raw profile diagnostics to the coherent-capture workflow:
per-variable units/availability, model surface altitude, retained
levels, range and usable hours at explicit altitudes. Do not repair
ECMWF by assumption. Audit output is not itself a forecast.

Extended GLO-30 mosaic: E001 frozen hash checked, E002 adjacent tile
identified by bounds and newly hashed. Original grid origin retained,
cropped to geometry plus 5.1 km halo. Primary cells take precedence;
east tile only fills missing cells. New lineage, not retroactive
modification of H3. Remaining missing cells remain unknown.
No promise of 100% coverage before real replay.

Dashboard: frozen H5 forecast displayed separately from historical
operator declarations and December 1 snowmaking. Exact H5/microclimate
hash and terrain lineage checked. Model cycles, UTC block starts,
member denominators and missing data shown; not live forecast or
opening status. 3D terrain, economics UI and calibrated predictions
remain pending. No production deployment.
