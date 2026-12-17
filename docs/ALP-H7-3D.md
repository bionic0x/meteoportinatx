# H7 — 3D terrain display

Two verified GLO-30 tiles, original H6 exposure and frozen ALP terrain.
Exact input SHA-256 chain checked, including both DEM tiles. Crop to
infrastructure plus 1 km; primary priority, east fills only missing cells.
30 m projected DEM, every second pixel used for the 60 m display mesh.
Null vertices are not filled; incomplete triangles are omitted.
Orthographic Canvas renderer with rotation, tilt and vertical exaggeration.
Piste and aerialway surface polylines overlaid on the mesh (X-ray;
no occlusion, no cable geometry). Sx and shaded direct solar values
are rendered on infrastructure samples, not interpolated across terrain.
Solar dates 21 Dec/15 Feb/20 Mar; 16 wind-from directions. Fixed color
scales, no claim of actual wind or observed radiation. No basemap,
navigation, live status or opening forecasts. ES/EN via dashboard.
Preview workflow builds the mesh from source tiles and verifies the
browser render and layer controls. No production deployment.
