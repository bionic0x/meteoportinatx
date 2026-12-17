# ALP-02c — Digital Terrain (experimental)

Capture run 49998688636 succeeded: 33 declared records, 37 aerialway ways,
59 station nodes. Artifact 17089854213, ZIP digest
sha256:3aa2aa26684b46b08ad132b72b1813028789e8cd3c444e7061a71624cf43a766.
It expires 2027-01-16. The replay workflow references that specific run.
Preserve the raw archive durably before expiration; do not treat it as
current lift state. No exact crosswalk match counts have been inspected here.

The original V3 rasters are outside Git. This pilot uses the same Copernicus
GLO-30 source, tile N42 E001, projected to UTM31N at 30 m independently.
It is not a byte-identical replay of V3. Input hashes are recorded. DSM
includes vegetation and buildings; lift profiles describe surface below
the line, NOT cable height, clearance or certified vertical rise.

Samples preserve original vertices and subdivide segments to <=30 m.
Horn slope/aspect is terrain slope, not piste-axis longitudinal grade.
Endpoint delta follows stored geometry order, not ski direction.
Missing data never becomes zero; full elevation range only if complete.
Sample extrema and median are descriptive, not official piste lengths.
No automatic links or operating directions.

Optional --exposure reuses GEO-05 Sx N/NW/W/S and direct radiation
for 21 Dec, with strict missing-data horizon checks (90 m steps to 5 km,
10-degree bins, same clear-sky model, no diffuse radiation). Disabled in
initial workflow to bound runtime; adjacent tile needed near eastern edge.
These are uncalibrated terrain indices, not wind speeds or retention.

Run: python scripts/alp_terrain.py --topology topology.json --capture raw.json
--dem path/to/GLO30.tif --out terrain.json [--exposure].
Rasterio is optional and imported only in CLI. Unit tests use synthetic
planes and no-data. The actual workflow is separate from regression.
Next: preserve capture, audit matches, include adjacent tile where needed,
review profiles, link to operational observations. No opening forecast.
