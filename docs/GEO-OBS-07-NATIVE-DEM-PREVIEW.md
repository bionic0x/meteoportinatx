# GEO-OBS-07 — Native archived IFS / DSM conditional replay

Scope: existing 0.8.0-dev research only. Reconstruct the frozen 18 Dec 2026 06 UTC IFS cycle from five immutable Actions ZIPs, fresh ecCodes decode of 125 atmospheric and 50 precipitation fields, 48 radiation field intervals. Verify source artifact ID/run/size/hash/CRC; no provider meteorological recapture. Optionally supply the five original ZIPs as coverage.zip, original.zip, selective.zip, atmosphere.zip and precipitation.zip via --originals, independently verified against original pins. Actions original readback is not a private-store restore.

Retrieve the two previously pinned public DSM tiles only; Terrain verifies SHA256. Three OSM polygons, 250 m UTM planar intersections. Admit only complete cells within the nominal nearest-node footprint (lat 42.375–42.625, lon 1.875–2.125), with known sampled DSM. Do not extrapolate other IFS nodes. Native 0.25 degree grid metadata checked on step3 2t. Geometry spacing is not atmospheric resolution. Representative DSM point, not area mean.

Fixed historical interval 09–12 UTC, lead 3–6. Interpolate instantaneous T/Td/P/U/V within adjacent endpoints, hold native horizontal SW/LW interval means. Compare horizontal control vs conditional 50% direct fraction screened by native DSM solar/horizon classification at each 300 s midpoint. MARGINAL/UNKNOWN/NIGHT -> missing conditional screen; no category interpolation. No plane transposition or lapse-rate adjustment. Two engines share prescribed -8 °C surface proxy, albedo .8, neutral sensible exchange, zero latent/ground/precipitation in shared fixed-mass experiment. Initial SWE 120 kg/m² and T=-8 °C are synthetic. H10 and H11 both receive same imposed boundary, reject unsupported state or H10 drainage before step commitment. Separate H10 72h native precipitation sensitivity is a one-cell reference with a feasible LP witness and omitted non-snow; not a distributed comparable H11 replay. No actual observations or validated forecast.

Reproduce with:
```sh
python -m pip install numpy==2.3.5 affine==2.4.0 shapely==2.1.2 pyproj==3.7.2 rasterio==1.4.3 scipy==1.16.3 eccodes==2.50.1 eccodeslib==2.50.2.38
python scripts/geo_obs_native_dem_replay.py --dem /private/pinned-dem --originals /private/five-original-zips --out native-replay.json
python scripts/geo_obs_research_preview.py --receipt native-replay.json --sha256 "$(sha256sum native-replay.json | cut -d' ' -f1)" --out preview.html
```
For an independently verified receipt, use the SHA-256 obtained from a separate trusted archive rather than computing it from an untrusted file. The generated static HTML is standalone, no remote requests or deployment. Public alpha remains NO GO, original full-scope acceptance unchanged. Attribution and product-specific redistribution review pending. ES: geometría real, forzamiento nativo archivado, estado inicial hipotético y respuesta condicional; sin asimilación.
