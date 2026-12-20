# ALP RC4 · Station-specific terrain preparation

Use the identical GEO-05 V3 terrain layers (UTM31N, 30 m, TPI 1000 m),
at the exact four coordinates defined by RC4. Do not copy the existing
nearest POI's TPI. Audit of the current coarse orography: DP→Das 1782 m,
Z3→Puigpedros 2756 m, Z9→Comabona 1363 m, ZD→Tossa d'Alp 787 m.
These are different locations. No TPI values inferred.

```sh
python scripts/alp_rc4_station_terrain.py --dem-dir "$SEPI_DATA/terrain/derived" \
  --manifest docs/datos/sepi-geo01/manifest.json --out station-terrain-audit.json
```

Requires existing local rasterio environment and the two derived GeoTIFFs
V3_z.tif and V3_tpi_1000m.tif. Hash both actual rasters, require identical
native 30 m UTM grid, preserve station elevation and report mismatch.
The 50 m review trigger is a conservative proposed review flag, not
calibration or approval. No data are automatically approved. Original
GEO-01 manifest records raw inputs, not derived raster checksums: the
derivation association needs independent verification. Never substitute
visualization tiles, model elevation or nearest POI values.

Next: perform real local extraction, attest derivation, review stations
and freeze same-cycle predicted local wind with explicit provenance.
No acquisition, credential, schedule, H10 or operational changes.
